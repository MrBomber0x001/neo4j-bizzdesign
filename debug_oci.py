import oci
from oci.signer import Signer
import requests
import json
import os
from dotenv import load_dotenv

load_dotenv()

config_path = os.path.expanduser(os.getenv('OCI_CONFIG_PATH', '~/.oci/config'))
profile = os.getenv('OCI_PROFILE', 'DEFAULT')

config = oci.config.from_file(config_path, profile)

signer = Signer(
    tenancy=config["tenancy"],
    user=config["user"],
    fingerprint=config["fingerprint"],
    private_key_file_location=config["key_file"],
    pass_phrase=config.get("pass_phrase")
)

base_endpoint = os.getenv('OCI_LLM_ENDPOINT')
endpoint = f"{base_endpoint}/20231130/actions/chat"
model_id = os.getenv('OCI_LLM_MODEL_ID')
compartment_id = os.getenv('OCI_COMPARTMENT_ID')

print(f"Testing endpoint: {endpoint}")
print(f"Model ID: {model_id}")
print(f"Compartment: {compartment_id}\n")

# Test multiple formats
formats = [
    # Format 1: Simple message
    {
        "message": "Hello, generate: MATCH (n) RETURN n LIMIT 5",
        "servingMode": {
            "servingType": "ON_DEMAND",
            "modelId": model_id
        },
        "compartmentId": compartment_id
    },
    # Format 2: With chatRequest wrapper
    {
        "compartmentId": compartment_id,
        "servingMode": {
            "servingType": "ON_DEMAND",
            "modelId": model_id
        },
        "chatRequest": {
            "message": "Hello, generate: MATCH (n) RETURN n LIMIT 5"
        }
    },
    # Format 3: Like your embeddings work
    {
        "message": "Hello",
        "servingMode": {
            "servingType": "ON_DEMAND",
            "modelId": model_id
        },
        "compartmentId": compartment_id,
        "maxTokens": 500,
        "temperature": 0.1
    }
]

for i, body in enumerate(formats, 1):
    print(f"\n{'='*60}")
    print(f"Testing Format {i}:")
    print(json.dumps(body, indent=2))
    print('='*60)

    try:
        response = requests.post(
            endpoint,
            data=json.dumps(body),
            headers={"Content-Type": "application/json"},
            auth=signer,
            timeout=30
        )

        print(f"Status: {response.status_code}")

        if response.status_code == 200:
            result = response.json()
            print("✅ SUCCESS!")
            print(f"Response keys: {result.keys()}")
            print(f"Full response:\n{json.dumps(result, indent=2)}")
            break
        else:
            print(f"❌ Failed: {response.text}")

    except Exception as e:
        print(f"❌ Error: {e}")
