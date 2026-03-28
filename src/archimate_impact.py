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

    def analyze_infrastructure_failure(self, node_name: str) -> Dict[str, Any]:
        """
        Analyze impact of infrastructure (server/database) failure

        Use Case: "If AppServer-01 goes down, what will be affected?"
        """
        infrastructure = self._find_element(node_name, "layer", "Technology")

        if not infrastructure:
            return {"error": f"Infrastructure node '{node_name}' not found"}

        infra_id = infrastructure["_id"]

        # Get directly affected applications (assigned to this infrastructure)
        directly_affected = self._find_sources_by_rel_type(
            infra_id, "AssignedTo", {"layer": "Application"}
        )
        directly_affected = [
            {"name": a["name"], "type": a["type"], "description": a.get("description", "")}
            for a in directly_affected
        ]

        # Get applications that access data on this server
        data_artifacts = self._find_sources_by_rel_type(
            infra_id, "AssignedTo", {"type": "TechnologyArtifact"}
        )
        data_affected = []
        for data in data_artifacts:
            apps = self._find_sources_by_rel_type(
                data["_id"], "AccessRelationship", {"layer": "Application"}
            )
            for app in apps:
                data_affected.append({
                    "name": app["name"],
                    "type": app["type"],
                    "reason": f"Cannot access {data['name']}"
                })

        # Combine direct impacts (dedupe by name)
        all_direct = {item["name"]: item for item in directly_affected + data_affected}.values()

        # Get indirectly affected applications
        direct_app_ids = [a["_id"] for a in self._find_sources_by_rel_type(
            infra_id, "AssignedTo", {"layer": "Application"}
        )]
        indirectly_affected = []
        for app_id in direct_app_ids:
            dependents = self._find_sources_by_rel_type(
                app_id, "ServingRelationship", {"layer": "Application"}
            )
            for dep in dependents:
                if dep["_id"] not in direct_app_ids:
                    affected_app_name = self.db.elements.find_one({"_id": app_id})["name"]
                    indirectly_affected.append({
                        "name": dep["name"],
                        "type": dep["type"],
                        "reason": f"Depends on {affected_app_name}"
                    })

        # Dedupe indirect
        indirectly_affected = list({item["name"]: item for item in indirectly_affected}.values())

        # Get affected business processes
        affected_processes = []
        for app_id in direct_app_ids:
            services = self._find_targets_by_rel_type(app_id, "RealizationRelationship")
            for svc in services:
                procs = self._find_targets_by_rel_type(
                    svc["_id"], "ServingRelationship", {"type": "BusinessProcess"}
                )
                for proc in procs:
                    affected_processes.append({
                        "name": proc["name"],
                        "description": proc.get("description", "")
                    })
        affected_processes = list({p["name"]: p for p in affected_processes}.values())

        # Get affected users/roles
        affected_users = []
        for app_id in direct_app_ids:
            roles = self._find_sources_by_rel_type(
                app_id, "UsedBy", {"type": "BusinessRole"}
            )
            for role in roles:
                affected_users.append({
                    "name": role["name"],
                    "description": role.get("description", "")
                })
        affected_users = list({u["name"]: u for u in affected_users}.values())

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

        # Get services provided by this application
        services = self._find_targets_by_rel_type(
            app_id, "RealizationRelationship", {"type": "ApplicationService"}
        )
        services = [{"name": s["name"], "description": s.get("description", "")} for s in services]

        # Get dependent applications
        dependent_apps = self._find_sources_by_rel_type(
            app_id, "ServingRelationship", {"layer": "Application"}
        )
        dependent_apps = [{
            "name": d["name"],
            "type": d["type"],
            "impact": f"Depends on {application['name']} for functionality"
        } for d in dependent_apps]

        # Get affected business processes
        svc_docs = self._find_targets_by_rel_type(app_id, "RealizationRelationship")
        affected_processes = []
        for svc in svc_docs:
            procs = self._find_targets_by_rel_type(
                svc["_id"], "ServingRelationship", {"type": "BusinessProcess"}
            )
            for proc in procs:
                affected_processes.append({
                    "name": proc["name"],
                    "description": proc.get("description", ""),
                    "impact": f"Cannot complete without {svc['name']}"
                })
        affected_processes = list({p["name"]: p for p in affected_processes}.values())

        # Get affected users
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

        # Get supporting services and their applications
        services = self._find_sources_by_rel_type(proc_id, "ServingRelationship")
        supporting_apps = []
        for svc in services:
            apps = self._find_sources_by_rel_type(svc["_id"], "RealizationRelationship")
            for app in apps:
                supporting_apps.append({
                    "name": app["name"],
                    "type": app["type"],
                    "category": app.get("category", ""),
                    "service": svc["name"],
                    "description": app.get("description", "")
                })
        supporting_apps = list({a["name"]: a for a in supporting_apps}.values())

        # Categorize by role
        primary = [app for app in supporting_apps if app.get("category") == "Core"]
        supporting = [app for app in supporting_apps if app.get("category") != "Core"]

        # Get infrastructure dependencies
        infrastructure = []
        for app in supporting_apps:
            app_doc = self.db.elements.find_one({"name": app["name"]})
            if app_doc:
                infra_list = self._find_targets_by_rel_type(
                    app_doc["_id"], "AssignedTo", {"layer": "Technology"}
                )
                for infra in infra_list:
                    infrastructure.append({
                        "name": infra["name"],
                        "type": infra["type"]
                    })
        infrastructure = list({i["name"]: i for i in infrastructure}.values())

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

        # Get directly used applications
        direct_apps = self._find_targets_by_rel_type(
            role_id, "UsedBy", {"layer": "Application"}
        )
        direct_apps_result = [
            {"name": a["name"], "type": a["type"], "category": a.get("category", "")}
            for a in direct_apps
        ]

        # Get supporting applications (dependencies of primary apps)
        supporting_apps = []
        for app in direct_apps:
            supports = self._find_targets_by_rel_type(
                app["_id"], "ServingRelationship", {"layer": "Application"}
            )
            for support in supports:
                supporting_apps.append({
                    "name": support["name"],
                    "type": support["type"],
                    "reason": f"Required by {app['name']}"
                })
        supporting_apps = list({s["name"]: s for s in supporting_apps}.values())

        # Get infrastructure dependencies (1-2 hops from direct apps)
        infrastructure = []
        for app in direct_apps:
            # Direct: app -> AssignedTo -> infra
            infra_direct = self._find_targets_by_rel_type(
                app["_id"], "AssignedTo", {"layer": "Technology"}
            )
            for infra in infra_direct:
                infrastructure.append({"name": infra["name"], "type": infra["type"]})

            # Via AccessRelationship: app -> AccessRelationship -> data -> AssignedTo -> infra
            data_nodes = self._find_targets_by_rel_type(app["_id"], "AccessRelationship")
            for data_node in data_nodes:
                infra_indirect = self._find_targets_by_rel_type(
                    data_node["_id"], "AssignedTo", {"layer": "Technology"}
                )
                for infra in infra_indirect:
                    infrastructure.append({"name": infra["name"], "type": infra["type"]})

        infrastructure = list({i["name"]: i for i in infrastructure}.values())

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
