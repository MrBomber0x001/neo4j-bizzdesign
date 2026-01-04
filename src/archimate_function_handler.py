import json
from typing import Dict, Any, List
from archimate_impact import ArchimateImpactAnalyzer


class ArchimateFunctionHandler:
    """Handles function calling for ArchiMate impact analysis"""

    def __init__(self):
        self.analyzer = ArchimateImpactAnalyzer()
        self.functions = self._define_functions()

    def _define_functions(self) -> List[Dict[str, Any]]:
        """Define available functions for the LLM"""
        return [
            {
                "name": "analyze_infrastructure_failure",
                "description": "Analyze impact of server/database failure. Use for: 'What if X server goes down', 'Impact of X failure'",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "node_name": {
                            "type": "string",
                            "description": "Name of the server or database (e.g., 'AppServer-01', 'DBServer-01')"
                        }
                    },
                    "required": ["node_name"]
                }
            },
            {
                "name": "analyze_application_failure",
                "description": "Analyze impact of application unavailability. Use for: 'What if X application fails', 'X system unavailable'",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "app_name": {
                            "type": "string",
                            "description": "Name of the application (e.g., 'Loan Management System', 'Credit Scoring System')"
                        }
                    },
                    "required": ["app_name"]
                }
            },
            {
                "name": "find_supporting_applications",
                "description": "Find applications that support a business process. Use for: 'Which apps support X process', 'What systems does X process need'",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "process_name": {
                            "type": "string",
                            "description": "Name of the business process (e.g., 'Loan Application Processing')"
                        }
                    },
                    "required": ["process_name"]
                }
            },
            {
                "name": "analyze_user_dependencies",
                "description": "Find systems a user role depends on. Use for: 'What does X role need', 'Systems for X user'",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "role_name": {
                            "type": "string",
                            "description": "Name of the user role (e.g., 'Loan Officer', 'Finance Manager')"
                        }
                    },
                    "required": ["role_name"]
                }
            }
        ]

    def get_functions_description(self) -> str:
        """Get formatted function descriptions for the LLM"""
        descriptions = []
        for func in self.functions:
            params = list(func["parameters"]["properties"].keys())
            descriptions.append(
                f"- {func['name']}({', '.join(params)}): {func['description']}")
        return "\n".join(descriptions)

    def execute_function(self, function_name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
        """Execute a function by name with arguments"""

        if function_name == "analyze_infrastructure_failure":
            return self.analyzer.analyze_infrastructure_failure(arguments["node_name"])

        elif function_name == "analyze_application_failure":
            return self.analyzer.analyze_application_failure(arguments["app_name"])

        elif function_name == "find_supporting_applications":
            return self.analyzer.find_supporting_applications(arguments["process_name"])

        elif function_name == "analyze_user_dependencies":
            return self.analyzer.analyze_user_dependencies(arguments["role_name"])

        else:
            return {"error": f"Unknown function: {function_name}"}

    def close(self):
        self.analyzer.close()
