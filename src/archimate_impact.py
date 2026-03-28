from pymongo import MongoClient
from typing import Dict, List, Any
import os
import re
from dotenv import load_dotenv

load_dotenv()


class ArchimateImpactAnalyzer:
    """Impact analysis for ArchiMate architecture models using MongoDB"""

    def __init__(self):
        self.client = MongoClient(os.getenv('MONGODB_URI', 'mongodb://localhost:27017'))
        self.db = self.client[os.getenv('MONGODB_DATABASE', 'archimate')]

    def close(self):
        self.client.close()

    def _find_element(self, name: str, filter_field: str, filter_value: str) -> dict:
        """Find an element by name with case-insensitive contains match"""
        return self.db.elements.find_one({
            "name": {"$regex": re.escape(name), "$options": "i"},
            filter_field: filter_value
        })

    def _find_targets_by_rel_type(self, source_id: str, rel_type: str, target_filter: dict = None) -> list:
        """Find elements connected via outgoing relationships of a given type"""
        rel_docs = list(self.db.relationships.find({"source": source_id, "type": rel_type}))
        if not rel_docs:
            return []
        target_ids = [r["target"] for r in rel_docs]
        query = {"_id": {"$in": target_ids}}
        if target_filter:
            query.update(target_filter)
        return list(self.db.elements.find(query))

    def _find_sources_by_rel_type(self, target_id: str, rel_type: str, source_filter: dict = None) -> list:
        """Find elements connected via incoming relationships of a given type"""
        rel_docs = list(self.db.relationships.find({"target": target_id, "type": rel_type}))
        if not rel_docs:
            return []
        source_ids = [r["source"] for r in rel_docs]
        query = {"_id": {"$in": source_ids}}
        if source_filter:
            query.update(source_filter)
        return list(self.db.elements.find(query))

    def _graph_lookup_outgoing(self, start_ids, initial_type, follow_type, max_depth=0):
        """
        Multi-hop outgoing traversal using $graphLookup.

        Follows: start_ids -[initial_type]-> intermediate -[follow_type]-> ... -> targets

        Returns (first_hop_targets, chain_targets) as sets of element IDs.
        """
        if not start_ids:
            return set(), set()
        if isinstance(start_ids, str):
            start_ids = [start_ids]

        pipeline = [
            {"$match": {"source": {"$in": start_ids}, "type": initial_type}},
            {"$graphLookup": {
                "from": "relationships",
                "startWith": "$target",
                "connectFromField": "target",
                "connectToField": "source",
                "as": "chain",
                "maxDepth": max_depth,
                "restrictSearchWithMatch": {"type": follow_type}
            }}
        ]
        results = list(self.db.relationships.aggregate(pipeline))

        first_hop = set()
        chain_ids = set()
        for doc in results:
            first_hop.add(doc["target"])
            for rel in doc.get("chain", []):
                chain_ids.add(rel["target"])
        return first_hop, chain_ids

    def _graph_lookup_incoming(self, start_ids, initial_type, follow_type, max_depth=0):
        """
        Multi-hop incoming traversal using $graphLookup.

        Follows: targets <-[follow_type]- intermediate <-[initial_type]- start_ids

        Returns (first_hop_sources, chain_sources) as sets of element IDs.
        """
        if not start_ids:
            return set(), set()
        if isinstance(start_ids, str):
            start_ids = [start_ids]

        pipeline = [
            {"$match": {"target": {"$in": start_ids}, "type": initial_type}},
            {"$graphLookup": {
                "from": "relationships",
                "startWith": "$source",
                "connectFromField": "source",
                "connectToField": "target",
                "as": "chain",
                "maxDepth": max_depth,
                "restrictSearchWithMatch": {"type": follow_type}
            }}
        ]
        results = list(self.db.relationships.aggregate(pipeline))

        first_hop = set()
        chain_ids = set()
        for doc in results:
            first_hop.add(doc["source"])
            for rel in doc.get("chain", []):
                chain_ids.add(rel["source"])
        return first_hop, chain_ids

    def analyze_infrastructure_failure(self, node_name: str) -> Dict[str, Any]:
        """
        Analyze impact of infrastructure (server/database) failure

        Use Case: "If AppServer-01 goes down, what will be affected?"
        """
        infrastructure = self._find_element(node_name, "layer", "Technology")

        if not infrastructure:
            return {"error": f"Infrastructure node '{node_name}' not found"}

        infra_id = infrastructure["_id"]

        # Direct apps assigned to this infra (single hop)
        directly_affected = self._find_sources_by_rel_type(
            infra_id, "AssignedTo", {"layer": "Application"}
        )
        directly_affected = [
            {"name": a["name"], "type": a["type"], "description": a.get("description", "")}
            for a in directly_affected
        ]

        # Apps that access data artifacts on this server via $graphLookup (2-hop):
        # infra <-[AssignedTo]- artifacts <-[AccessRelationship]- apps
        artifact_ids, data_app_ids = self._graph_lookup_incoming(
            [infra_id], "AssignedTo", "AccessRelationship"
        )
        data_app_elements = list(self.db.elements.find({
            "_id": {"$in": list(data_app_ids)}, "layer": "Application"
        }))
        artifact_names = {a["_id"]: a["name"] for a in self.db.elements.find({
            "_id": {"$in": list(artifact_ids)}
        })} if artifact_ids else {}
        # Map apps to their accessed artifacts for reason text
        access_rels = list(self.db.relationships.find({
            "source": {"$in": list(data_app_ids)}, "type": "AccessRelationship",
            "target": {"$in": list(artifact_ids)}
        })) if data_app_ids and artifact_ids else []
        app_artifact_map = {r["source"]: artifact_names.get(r["target"], "") for r in access_rels}
        data_affected = [{
            "name": app["name"], "type": app["type"],
            "reason": f"Cannot access {app_artifact_map.get(app['_id'], '')}"
        } for app in data_app_elements]

        all_direct = {item["name"]: item for item in directly_affected + data_affected}.values()

        # Get direct app IDs for downstream queries
        direct_app_ids = [a["_id"] for a in self._find_sources_by_rel_type(
            infra_id, "AssignedTo", {"layer": "Application"}
        )]

        # Indirectly affected apps via $graphLookup:
        # direct_apps <-[ServingRelationship]- dependent_apps
        dep_ids, _ = self._graph_lookup_incoming(
            direct_app_ids, "ServingRelationship", "ServingRelationship", max_depth=0
        )
        dep_ids -= set(direct_app_ids)
        indirect_elements = list(self.db.elements.find({
            "_id": {"$in": list(dep_ids)}, "layer": "Application"
        }))

        # Build reason map: which direct app does each indirect app depend on
        target_names = {e["_id"]: e["name"] for e in self.db.elements.find({"_id": {"$in": direct_app_ids}})}
        dep_rels = list(self.db.relationships.find({
            "source": {"$in": list(dep_ids)}, "type": "ServingRelationship",
            "target": {"$in": direct_app_ids}
        })) if dep_ids else []
        dep_reason = {r["source"]: target_names.get(r["target"], "") for r in dep_rels}
        indirectly_affected = [{
            "name": dep["name"], "type": dep["type"],
            "reason": f"Depends on {dep_reason.get(dep['_id'], '')}"
        } for dep in indirect_elements]

        # Affected processes via $graphLookup:
        # apps -[RealizationRelationship]-> services -[ServingRelationship]-> processes
        _, proc_ids = self._graph_lookup_outgoing(
            direct_app_ids, "RealizationRelationship", "ServingRelationship"
        )
        affected_processes = list(self.db.elements.find({
            "_id": {"$in": list(proc_ids)}, "type": "BusinessProcess"
        }))
        affected_processes = [
            {"name": p["name"], "description": p.get("description", "")}
            for p in affected_processes
        ]

        # Affected users via $graphLookup:
        # direct_apps <-[UsedBy]- users
        user_ids, _ = self._graph_lookup_incoming(
            direct_app_ids, "UsedBy", "UsedBy", max_depth=0
        )
        affected_users = list(self.db.elements.find({
            "_id": {"$in": list(user_ids)}, "type": "BusinessRole"
        }))
        affected_users = [
            {"name": u["name"], "description": u.get("description", "")}
            for u in affected_users
        ]

        all_direct_list = list(all_direct)
        return {
            "infrastructure": {
                "name": infrastructure["name"],
                "type": infrastructure["type"]
            },
            "directly_affected_applications": all_direct_list,
            "indirectly_affected_applications": indirectly_affected,
            "affected_business_processes": affected_processes,
            "affected_users": affected_users,
            "impact_summary": {
                "total_applications": len(all_direct_list) + len(indirectly_affected),
                "direct_count": len(all_direct_list),
                "indirect_count": len(indirectly_affected),
                "processes_count": len(affected_processes),
                "users_count": len(affected_users),
                "severity": self._calculate_severity(len(all_direct_list), len(affected_processes))
            },
            "explanation": self._generate_infrastructure_explanation(
                infrastructure["name"],
                all_direct_list,
                indirectly_affected,
                affected_processes,
                affected_users
            )
        }

    def analyze_application_failure(self, app_name: str) -> Dict[str, Any]:
        """
        Analyze impact of application failure

        Use Case: "What happens if Credit Scoring System is unavailable?"
        """
        application = self._find_element(app_name, "layer", "Application")

        if not application:
            return {"error": f"Application '{app_name}' not found"}

        app_id = application["_id"]

        # Services provided by this app (single hop)
        services = self._find_targets_by_rel_type(
            app_id, "RealizationRelationship", {"type": "ApplicationService"}
        )
        services = [{"name": s["name"], "description": s.get("description", "")} for s in services]

        # Dependent apps (single hop)
        dependent_apps = self._find_sources_by_rel_type(
            app_id, "ServingRelationship", {"layer": "Application"}
        )
        dependent_apps = [{
            "name": d["name"],
            "type": d["type"],
            "impact": f"Depends on {application['name']} for functionality"
        } for d in dependent_apps]

        # Affected processes via $graphLookup:
        # app -[RealizationRelationship]-> services -[ServingRelationship]-> processes
        svc_ids, proc_ids = self._graph_lookup_outgoing(
            [app_id], "RealizationRelationship", "ServingRelationship"
        )
        # Look up service names for impact descriptions
        svc_name_map = {s["_id"]: s["name"] for s in self.db.elements.find({"_id": {"$in": list(svc_ids)}})}
        proc_elements = list(self.db.elements.find({
            "_id": {"$in": list(proc_ids)}, "type": "BusinessProcess"
        }))

        # Map each process back to its serving service for impact text
        affected_processes = []
        proc_to_svc = {}
        for doc in self.db.relationships.aggregate([
            {"$match": {"source": {"$in": list(svc_ids)}, "type": "ServingRelationship"}},
        ]):
            if doc["target"] in proc_ids:
                proc_to_svc[doc["target"]] = svc_name_map.get(doc["source"], "")

        for proc in proc_elements:
            svc_name = proc_to_svc.get(proc["_id"], "")
            affected_processes.append({
                "name": proc["name"],
                "description": proc.get("description", ""),
                "impact": f"Cannot complete without {svc_name}" if svc_name else ""
            })
        affected_processes = list({p["name"]: p for p in affected_processes}.values())

        # Affected users (single hop)
        affected_users = self._find_sources_by_rel_type(
            app_id, "UsedBy", {"type": "BusinessRole"}
        )
        affected_users = [{"name": u["name"], "description": u.get("description", "")} for u in affected_users]

        return {
            "application": {
                "name": application["name"],
                "type": application["type"]
            },
            "direct_impact": {
                "unavailable_services": services
            },
            "indirect_impact": {
                "dependent_applications": dependent_apps,
                "blocked_processes": affected_processes
            },
            "business_impact": {
                "affected_users": affected_users,
                "description": self._generate_business_impact(affected_processes, affected_users)
            },
            "impact_summary": {
                "severity": "HIGH" if len(affected_processes) > 0 else "MEDIUM",
                "services_affected": len(services),
                "apps_affected": len(dependent_apps),
                "processes_affected": len(affected_processes)
            },
            "explanation": self._generate_application_explanation(
                application["name"],
                services,
                dependent_apps,
                affected_processes
            )
        }

    def find_supporting_applications(self, process_name: str) -> Dict[str, Any]:
        """
        Find applications that support a business process (reverse lookup)

        Use Case: "Which applications support Loan Application Processing?"
        """
        process = self._find_element(process_name, "type", "BusinessProcess")

        if not process:
            return {"error": f"Business process '{process_name}' not found"}

        proc_id = process["_id"]

        # $graphLookup incoming: process <-[Serving]- services <-[Realization]- apps
        svc_ids, app_ids = self._graph_lookup_incoming(
            [proc_id], "ServingRelationship", "RealizationRelationship"
        )

        # Look up service names to map app→service
        svc_name_map = {s["_id"]: s["name"] for s in self.db.elements.find({"_id": {"$in": list(svc_ids)}})}

        # Build app→service mapping from the realization relationships
        app_to_svc = {}
        for rel in self.db.relationships.find({
            "source": {"$in": list(app_ids)}, "type": "RealizationRelationship",
            "target": {"$in": list(svc_ids)}
        }):
            app_to_svc[rel["source"]] = svc_name_map.get(rel["target"], "")

        # Look up app elements
        app_elements = list(self.db.elements.find({"_id": {"$in": list(app_ids)}}))
        supporting_apps = [{
            "name": app["name"],
            "type": app["type"],
            "category": app.get("category", ""),
            "service": app_to_svc.get(app["_id"], ""),
            "description": app.get("description", "")
        } for app in app_elements]
        supporting_apps = list({a["name"]: a for a in supporting_apps}.values())

        primary = [app for app in supporting_apps if app.get("category") == "Core"]
        supporting = [app for app in supporting_apps if app.get("category") != "Core"]

        # Infrastructure dependencies: batch query for all supporting app IDs
        infra_rels = list(self.db.relationships.find({
            "source": {"$in": list(app_ids)}, "type": "AssignedTo"
        }))
        infra_target_ids = [r["target"] for r in infra_rels]
        infrastructure = list(self.db.elements.find({
            "_id": {"$in": infra_target_ids}, "layer": "Technology"
        }))
        infrastructure = list({i["name"]: {"name": i["name"], "type": i["type"]}
                               for i in infrastructure}.values())

        return {
            "business_process": {
                "name": process["name"],
                "description": process.get("description", "")
            },
            "primary_applications": primary,
            "supporting_applications": supporting,
            "infrastructure_dependencies": infrastructure,
            "summary": {
                "total_applications": len(supporting_apps),
                "primary_count": len(primary),
                "supporting_count": len(supporting),
                "infrastructure_count": len(infrastructure)
            },
            "explanation": self._generate_supporting_apps_explanation(
                process["name"],
                primary,
                supporting,
                infrastructure
            )
        }

    def analyze_user_dependencies(self, role_name: str) -> Dict[str, Any]:
        """
        Find what systems a user role depends on

        Use Case: "Which systems does a Loan Officer depend on to do their job?"
        """
        role = self._find_element(role_name, "type", "BusinessRole")

        if not role:
            return {"error": f"Role '{role_name}' not found"}

        role_id = role["_id"]

        # Direct apps (single hop)
        direct_apps = self._find_targets_by_rel_type(
            role_id, "UsedBy", {"layer": "Application"}
        )
        direct_app_ids = [a["_id"] for a in direct_apps]
        direct_apps_result = [
            {"name": a["name"], "type": a["type"], "category": a.get("category", "")}
            for a in direct_apps
        ]

        # Supporting apps via $graphLookup:
        # direct_apps -[ServingRelationship]-> support_apps
        support_ids, _ = self._graph_lookup_outgoing(
            direct_app_ids, "ServingRelationship", "ServingRelationship", max_depth=0
        )
        support_elements = list(self.db.elements.find({
            "_id": {"$in": list(support_ids)}, "layer": "Application"
        }))

        # Build reason map
        app_names = {a["_id"]: a["name"] for a in direct_apps}
        sup_rels = list(self.db.relationships.find({
            "source": {"$in": direct_app_ids}, "type": "ServingRelationship",
            "target": {"$in": list(support_ids)}
        })) if support_ids else []
        sup_reason = {r["target"]: app_names.get(r["source"], "") for r in sup_rels}
        supporting_apps = [{
            "name": sup["name"], "type": sup["type"],
            "reason": f"Required by {sup_reason.get(sup['_id'], '')}"
        } for sup in support_elements]

        # Infrastructure via $graphLookup:
        # apps -[AccessRelationship]-> data -[AssignedTo]-> infra (2-hop)
        _, infra_via_data = self._graph_lookup_outgoing(
            direct_app_ids, "AccessRelationship", "AssignedTo"
        )

        # Direct infra: apps -[AssignedTo]-> infra (batch single hop)
        direct_infra_rels = list(self.db.relationships.find({
            "source": {"$in": direct_app_ids}, "type": "AssignedTo"
        }))
        direct_infra_ids = set(r["target"] for r in direct_infra_rels)

        # Combine all infra IDs
        all_infra_ids = direct_infra_ids | infra_via_data
        infrastructure = list(self.db.elements.find({
            "_id": {"$in": list(all_infra_ids)}, "layer": "Technology"
        }))
        infrastructure = list({i["name"]: {"name": i["name"], "type": i["type"]}
                               for i in infrastructure}.values())

        return {
            "role": {
                "name": role["name"],
                "description": role.get("description", "")
            },
            "primary_systems": direct_apps_result,
            "supporting_systems": supporting_apps,
            "infrastructure_dependencies": infrastructure,
            "summary": {
                "total_dependencies": len(direct_apps_result) + len(supporting_apps) + len(infrastructure),
                "primary_count": len(direct_apps_result),
                "supporting_count": len(supporting_apps),
                "infrastructure_count": len(infrastructure)
            },
            "explanation": self._generate_user_dependencies_explanation(
                role["name"],
                direct_apps_result,
                supporting_apps,
                infrastructure
            )
        }

    def search_element(self, name: str) -> List[Dict[str, Any]]:
        """Search for elements by name (fuzzy match)"""
        results = list(self.db.elements.find(
            {"name": {"$regex": re.escape(name), "$options": "i"}},
            {"_id": 1, "name": 1, "type": 1, "layer": 1}
        ).limit(10))
        return [{"id": r["_id"], "name": r["name"], "type": r["type"], "layer": r["layer"]} for r in results]

    # Helper methods for generating explanations

    def _calculate_severity(self, direct_count: int, process_count: int) -> str:
        """Calculate impact severity"""
        if direct_count >= 2 and process_count >= 1:
            return "CRITICAL"
        elif direct_count >= 1 and process_count >= 1:
            return "HIGH"
        elif direct_count >= 1:
            return "MEDIUM"
        return "LOW"

    def _generate_infrastructure_explanation(self, infra_name, direct, indirect, processes, users):
        """Generate human-readable explanation for infrastructure failure"""
        explanation = f"{infra_name} hosts {len(direct)} application(s). "

        if direct:
            app_names = [app["name"] for app in direct]
            explanation += f"When it goes down, {', '.join(app_names)} will stop functioning. "

        if indirect:
            explanation += f"This cascades to {len(indirect)} dependent application(s). "

        if processes:
            proc_names = [p["name"] for p in processes]
            explanation += f"Business processes affected: {', '.join(proc_names)}. "

        if users:
            user_names = [u["name"] for u in users]
            explanation += f"Users impacted: {', '.join(user_names)}."

        return explanation

    def _generate_application_explanation(self, app_name, services, dependents, processes):
        """Generate explanation for application failure"""
        explanation = f"If {app_name} becomes unavailable, "

        if services:
            svc_names = [s["name"] for s in services]
            explanation += f"{', '.join(svc_names)} will not be available. "

        if dependents:
            explanation += f"{len(dependents)} dependent application(s) will be affected. "

        if processes:
            explanation += f"Business processes like {processes[0]['name']} will be blocked. "

        return explanation

    def _generate_supporting_apps_explanation(self, proc_name, primary, supporting, infrastructure):
        """Generate explanation for supporting applications"""
        explanation = f"{proc_name} is supported by "

        if primary:
            primary_names = [app["name"] for app in primary]
            explanation += f"{', '.join(primary_names)} (primary), "

        if supporting:
            support_names = [app["name"] for app in supporting]
            explanation += f"and {', '.join(support_names)} (supporting). "

        explanation += "Failure in any of these may disrupt the process."

        return explanation

    def _generate_user_dependencies_explanation(self, role_name, primary, supporting, infrastructure):
        """Generate explanation for user dependencies"""
        explanation = f"{role_name} depends on "

        if primary:
            primary_names = [app["name"] for app in primary]
            explanation += f"{', '.join(primary_names)} as primary system(s). "

        if supporting:
            explanation += f"Backend systems include {len(supporting)} supporting application(s). "

        if infrastructure:
            infra_names = [infra["name"] for infra in infrastructure]
            explanation += f"Infrastructure: {', '.join(infra_names)}."

        return explanation

    def _generate_business_impact(self, processes, users):
        """Generate business impact description"""
        if processes and users:
            return f"{len(processes)} business process(es) will be disrupted, affecting {len(users)} user role(s)"
        elif processes:
            return f"{len(processes)} business process(es) will be disrupted"
        elif users:
            return f"{len(users)} user role(s) will be affected"
        return "Limited business impact"
