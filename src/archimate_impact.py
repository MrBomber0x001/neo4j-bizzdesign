from neo4j import GraphDatabase
from typing import Dict, List, Any
import os
from dotenv import load_dotenv

load_dotenv()


class ArchimateImpactAnalyzer:
    """Impact analysis for ArchiMate architecture models"""

    def __init__(self):
        self.driver = GraphDatabase.driver(
            os.getenv('NEO4J_URI'),
            auth=(os.getenv('NEO4J_USERNAME'), os.getenv('NEO4J_PASSWORD'))
        )

    def close(self):
        self.driver.close()

    def analyze_infrastructure_failure(self, node_name: str) -> Dict[str, Any]:
        """
        Analyze impact of infrastructure (server/database) failure

        Use Case: "If AppServer-01 goes down, what will be affected?"

        Returns:
            - Directly affected applications
            - Indirectly affected applications  
            - Affected business processes
            - Affected users/roles
        """
        with self.driver.session() as session:
            # Find the infrastructure node
            infrastructure = session.run("""
                MATCH (n:ArchimateElement)
                WHERE toLower(n.name) CONTAINS toLower($name)
                  AND n.layer = 'Technology'
                RETURN n.id as id, n.name as name, n.type as type
                LIMIT 1
            """, name=node_name).single()

            if not infrastructure:
                return {"error": f"Infrastructure node '{node_name}' not found"}

            # Get directly affected applications (deployed on this infrastructure)
            directly_affected = session.run("""
                MATCH (infra:ArchimateElement {id: $id})<-[:AssignedTo]-(app:ArchimateElement)
                WHERE app.layer = 'Application'
                RETURN DISTINCT app.name as name, app.type as type, app.description as description
            """, id=infrastructure["id"]).data()

            # Get applications that access data on this server
            data_affected = session.run("""
                MATCH (infra:ArchimateElement {id: $id})<-[:AssignedTo]-(data:ArchimateElement)
                WHERE data.type = 'TechnologyArtifact'
                MATCH (app:ArchimateElement)-[:AccessRelationship]->(data)
                WHERE app.layer = 'Application'
                RETURN DISTINCT app.name as name, app.type as type, 'Cannot access ' + data.name as reason
            """, id=infrastructure["id"]).data()

            # Combine direct impacts
            all_direct = {
                item["name"]: item for item in directly_affected + data_affected}.values()

            # Get indirectly affected applications (depend on directly affected ones)
            indirectly_affected = session.run("""
                MATCH (infra:ArchimateElement {id: $id})<-[:AssignedTo]-(affected:ArchimateElement)
                WHERE affected.layer = 'Application'
                MATCH (dependent:ArchimateElement)-[:ServingRelationship]->(affected)
                WHERE dependent.layer = 'Application'
                  AND NOT (dependent)-[:AssignedTo]->(infra)
                RETURN DISTINCT dependent.name as name, 
                       dependent.type as type,
                       'Depends on ' + affected.name as reason
            """, id=infrastructure["id"]).data()

            # Get affected business processes
            affected_processes = session.run("""
                MATCH (infra:ArchimateElement {id: $id})<-[:AssignedTo]-(app:ArchimateElement)
                MATCH (app)-[:RealizationRelationship]->(svc:ArchimateElement)
                MATCH (svc)-[:ServingRelationship]->(proc:ArchimateElement)
                WHERE proc.type = 'BusinessProcess'
                RETURN DISTINCT proc.name as name, proc.description as description
            """, id=infrastructure["id"]).data()

            # Get affected users/roles
            affected_users = session.run("""
                MATCH (infra:ArchimateElement {id: $id})<-[:AssignedTo]-(app:ArchimateElement)
                MATCH (role:ArchimateElement)-[:UsedBy]->(app)
                WHERE role.type = 'BusinessRole'
                RETURN DISTINCT role.name as name, role.description as description
            """, id=infrastructure["id"]).data()

            return {
                "infrastructure": {
                    "name": infrastructure["name"],
                    "type": infrastructure["type"]
                },
                "directly_affected_applications": list(all_direct),
                "indirectly_affected_applications": indirectly_affected,
                "affected_business_processes": affected_processes,
                "affected_users": affected_users,
                "impact_summary": {
                    "total_applications": len(list(all_direct)) + len(indirectly_affected),
                    "direct_count": len(list(all_direct)),
                    "indirect_count": len(indirectly_affected),
                    "processes_count": len(affected_processes),
                    "users_count": len(affected_users),
                    "severity": self._calculate_severity(len(list(all_direct)), len(affected_processes))
                },
                "explanation": self._generate_infrastructure_explanation(
                    infrastructure["name"],
                    list(all_direct),
                    indirectly_affected,
                    affected_processes,
                    affected_users
                )
            }

    def analyze_application_failure(self, app_name: str) -> Dict[str, Any]:
        """
        Analyze impact of application failure

        Use Case: "What happens if Credit Scoring System is unavailable?"

        Returns:
            - Direct impact (services unavailable)
            - Indirect impact (dependent applications)
            - Business impact (processes blocked)
        """
        with self.driver.session() as session:
            # Find the application
            application = session.run("""
                MATCH (n:ArchimateElement)
                WHERE toLower(n.name) CONTAINS toLower($name)
                  AND n.layer = 'Application'
                RETURN n.id as id, n.name as name, n.type as type
                LIMIT 1
            """, name=app_name).single()

            if not application:
                return {"error": f"Application '{app_name}' not found"}

            # Get services provided by this application
            services = session.run("""
                MATCH (app:ArchimateElement {id: $id})-[:RealizationRelationship]->(svc:ArchimateElement)
                WHERE svc.type = 'ApplicationService'
                RETURN svc.name as name, svc.description as description
            """, id=application["id"]).data()

            # Get dependent applications
            dependent_apps = session.run("""
                MATCH (app:ArchimateElement {id: $id})
                MATCH (dependent:ArchimateElement)-[:ServingRelationship]->(app)
                WHERE dependent.layer = 'Application'
                RETURN dependent.name as name, 
                       dependent.type as type,
                       'Depends on ' + app.name + ' for functionality' as impact
            """, id=application["id"]).data()

            # Get affected business processes
            affected_processes = session.run("""
                MATCH (app:ArchimateElement {id: $id})-[:RealizationRelationship]->(svc)
                MATCH (svc)-[:ServingRelationship]->(proc:ArchimateElement)
                WHERE proc.type = 'BusinessProcess'
                RETURN proc.name as name, 
                       proc.description as description,
                       'Cannot complete without ' + svc.name as impact
            """, id=application["id"]).data()

            # Get affected users
            affected_users = session.run("""
                MATCH (role:ArchimateElement)-[:UsedBy]->(app:ArchimateElement {id: $id})
                WHERE role.type = 'BusinessRole'
                RETURN role.name as name, role.description as description
            """, id=application["id"]).data()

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

        Returns:
            - Primary applications
            - Supporting applications
            - Infrastructure dependencies
        """
        with self.driver.session() as session:
            # Find the process
            process = session.run("""
                MATCH (n:ArchimateElement)
                WHERE toLower(n.name) CONTAINS toLower($name)
                  AND n.type = 'BusinessProcess'
                RETURN n.id as id, n.name as name, n.description as description
                LIMIT 1
            """, name=process_name).single()

            if not process:
                return {"error": f"Business process '{process_name}' not found"}

            # Get supporting services and their applications
            supporting_apps = session.run("""
                MATCH (proc:ArchimateElement {id: $id})<-[:ServingRelationship]-(svc:ArchimateElement)
                MATCH (app:ArchimateElement)-[:RealizationRelationship]->(svc)
                RETURN DISTINCT app.name as name, 
                       app.type as type,
                       app.category as category,
                       svc.name as service,
                       app.description as description
            """, id=process["id"]).data()

            # Categorize by role
            primary = [app for app in supporting_apps if app.get(
                "category") == "Core"]
            supporting = [app for app in supporting_apps if app.get(
                "category") != "Core"]

            # Get infrastructure dependencies
            infrastructure = session.run("""
                MATCH (proc:ArchimateElement {id: $id})<-[:ServingRelationship]-(svc)
                MATCH (app:ArchimateElement)-[:RealizationRelationship]->(svc)
                MATCH (app)-[:AssignedTo]->(infra:ArchimateElement)
                WHERE infra.layer = 'Technology'
                RETURN DISTINCT infra.name as name, infra.type as type
            """, id=process["id"]).data()

            return {
                "business_process": {
                    "name": process["name"],
                    "description": process["description"]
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

        Returns:
            - Primary systems
            - Supporting systems
            - Infrastructure dependencies
        """
        with self.driver.session() as session:
            # Find the role
            role = session.run("""
                MATCH (n:ArchimateElement)
                WHERE toLower(n.name) CONTAINS toLower($name)
                  AND n.type = 'BusinessRole'
                RETURN n.id as id, n.name as name, n.description as description
                LIMIT 1
            """, name=role_name).single()

            if not role:
                return {"error": f"Role '{role_name}' not found"}

            # Get directly used applications
            direct_apps = session.run("""
                MATCH (role:ArchimateElement {id: $id})-[:UsedBy]->(app:ArchimateElement)
                WHERE app.layer = 'Application'
                RETURN app.name as name, app.type as type, app.category as category
            """, id=role["id"]).data()

            # Get supporting applications (dependencies of primary apps)
            supporting_apps = session.run("""
                MATCH (role:ArchimateElement {id: $id})-[:UsedBy]->(app)
                MATCH (app)-[:ServingRelationship]->(support:ArchimateElement)
                WHERE support.layer = 'Application'
                RETURN DISTINCT support.name as name, 
                       support.type as type,
                       'Required by ' + app.name as reason
            """, id=role["id"]).data()

            # Get infrastructure dependencies
            infrastructure = session.run("""
                MATCH (role:ArchimateElement {id: $id})-[:UsedBy]->(app)
                MATCH path = (app)-[:AssignedTo|AccessRelationship*1..2]->(infra)
                WHERE infra.layer = 'Technology'
                RETURN DISTINCT infra.name as name, infra.type as type
            """, id=role["id"]).data()

            return {
                "role": {
                    "name": role["name"],
                    "description": role["description"]
                },
                "primary_systems": direct_apps,
                "supporting_systems": supporting_apps,
                "infrastructure_dependencies": infrastructure,
                "summary": {
                    "total_dependencies": len(direct_apps) + len(supporting_apps) + len(infrastructure),
                    "primary_count": len(direct_apps),
                    "supporting_count": len(supporting_apps),
                    "infrastructure_count": len(infrastructure)
                },
                "explanation": self._generate_user_dependencies_explanation(
                    role["name"],
                    direct_apps,
                    supporting_apps,
                    infrastructure
                )
            }

    def search_element(self, name: str) -> List[Dict[str, Any]]:
        """Search for elements by name (fuzzy match)"""
        with self.driver.session() as session:
            results = session.run("""
                MATCH (n:ArchimateElement)
                WHERE toLower(n.name) CONTAINS toLower($name)
                RETURN n.id as id, n.name as name, n.type as type, n.layer as layer
                LIMIT 10
            """, name=name).data()
            return results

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
