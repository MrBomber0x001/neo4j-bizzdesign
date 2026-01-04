from archimate_function_handler import ArchimateFunctionHandler
from oci_llm import OCILLM
import os
import sys
from dotenv import load_dotenv
import json
import re

sys.path.insert(0, os.path.dirname(__file__))

load_dotenv()

print("🤖 Initializing ArchiMate Impact Analysis Chatbot...\n")
llm = OCILLM()
function_handler = ArchimateFunctionHandler()

FUNCTION_CALLING_TEMPLATE = """You are an enterprise architecture assistant. Analyze the question and respond ONLY with valid JSON.

Available functions:
{functions}

Sample elements:
- AppServer-01, AppServer-02, DBServer-01 (servers)
- Loan Management System, Credit Scoring System (applications)
- Loan Application Processing (business process)
- Loan Officer (user role)

User Question: {question}

Respond with ONLY ONE of these JSON formats (no extra text):

For impact analysis:
{{"function": "function_name", "arguments": {{"node_name": "exact name"}}}}

For general questions:
{{"answer": "your response"}}

JSON Response:"""

print("🏢 ArchiMate Impact Analysis Chatbot Ready!")
print("   Enterprise Architecture • Impact Analysis • Dependency Mapping")
print("\nAsk questions about your architecture.\n")

examples = [
    "If AppServer-01 goes down, what will be affected?",
    "What happens if Credit Scoring System is unavailable?",
    "Which applications support Loan Application Processing?",
    "What systems does a Loan Officer depend on?",
    "Impact analysis for DBServer-01",
]

print("💡 Example questions:")
for i, ex in enumerate(examples, 1):
    print(f"   {i}. {ex}")
print("\n" + "="*80 + "\n")


def extract_json(text: str) -> dict:
    """Extract JSON from LLM response"""
    # Remove markdown code blocks
    text = re.sub(r'```json\s*', '', text)
    text = re.sub(r'```\s*', '', text)

    # Find JSON object
    json_match = re.search(r'\{.*\}', text, re.DOTALL)
    if json_match:
        try:
            return json.loads(json_match.group())
        except json.JSONDecodeError:
            pass

    # Try the whole text
    try:
        return json.loads(text.strip())
    except json.JSONDecodeError:
        return {"error": "Could not parse response", "raw": text}


def format_impact_result(result: dict):
    """Format impact analysis result for display"""
    if "error" in result:
        print(f"❌ {result['error']}")
        return

    print("="*80)
    print(f"📊 IMPACT ANALYSIS REPORT")
    print("="*80 + "\n")

    # Node being analyzed
    if "infrastructure" in result:
        node = result["infrastructure"]
        print(f"🖥️  Infrastructure: {node['name']} ({node['type']})\n")
    elif "application" in result:
        node = result["application"]
        print(f"💼 Application: {node['name']} ({node['type']})\n")
    elif "business_process" in result:
        node = result["business_process"]
        print(f"📋 Business Process: {node['name']}\n")
    elif "role" in result:
        node = result["role"]
        print(f"👤 User Role: {node['name']}\n")

    # Explanation
    if "explanation" in result:
        print("💬 Explanation:")
        print(f"   {result['explanation']}\n")

    # Summary
    if "impact_summary" in result:
        print("📈 Impact Summary:")
        summary = result["impact_summary"]
        if "severity" in summary:
            severity_emoji = {"CRITICAL": "🔴",
                              "HIGH": "🟠", "MEDIUM": "🟡", "LOW": "🟢"}
            emoji = severity_emoji.get(summary["severity"], "⚪")
            print(f"   {emoji} Severity: {summary['severity']}")
        for key, value in summary.items():
            if key != "severity":
                print(f"   • {key.replace('_', ' ').title()}: {value}")
        print()

    # Detailed impacts
    if "directly_affected_applications" in result and result["directly_affected_applications"]:
        print("🔴 Directly Affected Applications:")
        for app in result["directly_affected_applications"]:
            print(f"   • {app['name']}")
            if "reason" in app:
                print(f"     → {app['reason']}")
        print()

    if "indirectly_affected_applications" in result and result["indirectly_affected_applications"]:
        print("🟠 Indirectly Affected Applications:")
        for app in result["indirectly_affected_applications"]:
            print(f"   • {app['name']}")
            if "reason" in app:
                print(f"     → {app['reason']}")
        print()

    if "affected_business_processes" in result and result["affected_business_processes"]:
        print("📋 Affected Business Processes:")
        for proc in result["affected_business_processes"]:
            print(f"   • {proc['name']}")
            if "impact" in proc:
                print(f"     → {proc['impact']}")
        print()

    if "affected_users" in result and result["affected_users"]:
        print("👥 Affected Users:")
        for user in result["affected_users"]:
            print(f"   • {user['name']}")
        print()

    # Direct impact (for application failures)
    if "direct_impact" in result:
        direct = result["direct_impact"]
        if "unavailable_services" in direct and direct["unavailable_services"]:
            print("🚫 Unavailable Services:")
            for svc in direct["unavailable_services"]:
                print(f"   • {svc['name']}")
            print()

    # Indirect impact
    if "indirect_impact" in result:
        indirect = result["indirect_impact"]
        if "dependent_applications" in indirect and indirect["dependent_applications"]:
            print("🔗 Dependent Applications:")
            for app in indirect["dependent_applications"]:
                print(f"   • {app['name']}")
                if "impact" in app:
                    print(f"     → {app['impact']}")
            print()

        if "blocked_processes" in indirect and indirect["blocked_processes"]:
            print("⚠️  Blocked Processes:")
            for proc in indirect["blocked_processes"]:
                print(f"   • {proc['name']}")
                if "impact" in proc:
                    print(f"     → {proc['impact']}")
            print()

    # Supporting applications
    if "primary_applications" in result:
        if result["primary_applications"]:
            print("🎯 Primary Applications:")
            for app in result["primary_applications"]:
                print(f"   • {app['name']} - {app['service']}")
            print()

        if result.get("supporting_applications"):
            print("🔧 Supporting Applications:")
            for app in result["supporting_applications"]:
                print(f"   • {app['name']} - {app['service']}")
            print()

    # User dependencies
    if "primary_systems" in result:
        if result["primary_systems"]:
            print("💻 Primary Systems:")
            for sys in result["primary_systems"]:
                print(f"   • {sys['name']}")
            print()

        if result.get("supporting_systems"):
            print("⚙️  Supporting Systems:")
            for sys in result["supporting_systems"]:
                print(f"   • {sys['name']}")
                if "reason" in sys:
                    print(f"     → {sys['reason']}")
            print()

    # Infrastructure
    if "infrastructure_dependencies" in result and result["infrastructure_dependencies"]:
        print("🖥️  Infrastructure Dependencies:")
        for infra in result["infrastructure_dependencies"]:
            print(f"   • {infra['name']} ({infra['type']})")
        print()


while True:
    question = input("❓ Your question: ").strip()

    if question.lower() in ['quit', 'exit', 'q']:
        print("\n👋 Goodbye!")
        break

    if not question:
        continue

    # Handle numbered shortcuts
    if question.isdigit():
        q_num = int(question)
        if 1 <= q_num <= len(examples):
            question = examples[q_num - 1]
            print(f"   → {question}")
        else:
            continue

    try:
        print("\n⏳ Analyzing question...\n")

        # Ask LLM
        prompt = FUNCTION_CALLING_TEMPLATE.format(
            functions=function_handler.get_functions_description(),
            question=question
        )

        response = llm.invoke(prompt, temperature=0.1)

        # Extract JSON
        parsed = extract_json(response)

        if "function" in parsed:
            func_name = parsed["function"]
            arguments = parsed["arguments"]

            print(
                f"🔧 Calling: {func_name}({', '.join(f'{k}={v}' for k, v in arguments.items())})\n")

            result = function_handler.execute_function(func_name, arguments)
            format_impact_result(result)

        elif "answer" in parsed:
            print(f"💬 Answer:\n   {parsed['answer']}")

        elif "error" in parsed:
            print(f"❌ {parsed['error']}")
            print(f"Raw response: {parsed.get('raw', response)}")

        print("\n" + "="*80 + "\n")

    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()
        print("\n" + "="*80 + "\n")

function_handler.close()
print("\n✅ Chatbot closed.")
