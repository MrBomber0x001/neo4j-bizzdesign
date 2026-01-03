import oci
from oci.signer import Signer
import requests
import json
from typing import List
import os
from dotenv import load_dotenv

load_dotenv()


class OCIEmbeddings:
    """OCI Generative AI embedding service for Neo4j"""

    def __init__(self):
        # Load OCI config
        config_path = os.path.expanduser(
            os.getenv('OCI_CONFIG_PATH', '~/.oci/config'))
        profile = os.getenv('OCI_PROFILE', 'DEFAULT')

        self.config = oci.config.from_file(config_path, profile)

        # Create signer for authentication
        self.signer = Signer(
            tenancy=self.config["tenancy"],
            user=self.config["user"],
            fingerprint=self.config["fingerprint"],
            private_key_file_location=self.config["key_file"],
            pass_phrase=self.config.get("pass_phrase")
        )

        self.endpoint = os.getenv('OCI_EMBEDDING_ENDPOINT')
        self.model_id = os.getenv('OCI_EMBEDDING_MODEL_ID')
        self.compartment_id = os.getenv('OCI_COMPARTMENT_ID')
        self.dimension = int(os.getenv('EMBEDDING_DIMENSION', '1024'))

        print(f"✅ OCI Embeddings initialized")
        print(f"   Endpoint: {self.endpoint}")
        print(f"   Model: {self.model_id[:50]}...")
        print(f"   Dimension: {self.dimension}")

    def embed_query(self, text: str) -> List[float]:
        """Generate embedding for a single text (synchronous)"""
        try:
            body = {
                "inputs": [text],
                "servingMode": {
                    "servingType": "ON_DEMAND",
                    "modelId": self.model_id
                },
                "truncate": "END",
                "compartmentId": self.compartment_id
            }

            response = requests.post(
                self.endpoint,
                data=json.dumps(body),
                headers={"Content-Type": "application/json"},
                auth=self.signer,
                timeout=30
            )

            if response.status_code != 200:
                raise Exception(
                    f"OCI embedding failed: {response.status_code} - {response.text}")

            result = response.json()
            embeddings = result.get("embeddings", [])

            if not embeddings:
                raise Exception("No embedding returned from OCI")

            return embeddings[0]

        except Exception as e:
            print(f"❌ Failed to generate OCI embedding: {e}")
            raise

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        """Generate embeddings for multiple texts (batch processing)"""
        try:
            # Process in batches of 96 (OCI limit)
            batch_size = 96
            all_embeddings = []

            total_batches = (len(texts) + batch_size - 1) // batch_size
            print(
                f"📦 Processing {len(texts)} texts in {total_batches} batches...")

            for i in range(0, len(texts), batch_size):
                batch = texts[i:i + batch_size]
                batch_num = i // batch_size + 1

                body = {
                    "inputs": batch,
                    "servingMode": {
                        "servingType": "ON_DEMAND",
                        "modelId": self.model_id
                    },
                    "truncate": "END",
                    "compartmentId": self.compartment_id
                }

                response = requests.post(
                    self.endpoint,
                    data=json.dumps(body),
                    headers={"Content-Type": "application/json"},
                    auth=self.signer,
                    timeout=60
                )

                if response.status_code != 200:
                    raise Exception(
                        f"OCI batch embedding failed: {response.status_code} - {response.text}")

                result = response.json()
                batch_embeddings = result.get("embeddings", [])
                all_embeddings.extend(batch_embeddings)

                print(
                    f"  ✅ Batch {batch_num}/{total_batches}: {len(batch_embeddings)} embeddings")

            return all_embeddings

        except Exception as e:
            print(f"❌ Failed to generate OCI batch embeddings: {e}")
            raise
