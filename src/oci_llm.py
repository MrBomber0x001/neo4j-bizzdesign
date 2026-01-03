import oci
import os
from dotenv import load_dotenv
import logging

load_dotenv()
logger = logging.getLogger(__name__)


class OCILLM:
    """OCI Generative AI LLM using the correct format"""

    def __init__(self):
        config_path = os.path.expanduser(
            os.getenv('OCI_CONFIG_PATH', '~/.oci/config'))
        profile = os.getenv('OCI_PROFILE', 'DEFAULT')

        config = oci.config.from_file(config_path, profile)

        # Initialize OCI client with endpoint
        endpoint = os.getenv('OCI_LLM_ENDPOINT')
        self.client = oci.generative_ai_inference.GenerativeAiInferenceClient(
            config=config,
            service_endpoint=endpoint,
            retry_strategy=oci.retry.NoneRetryStrategy(),
            timeout=(10, 240)
        )

        self.model_id = os.getenv('OCI_LLM_MODEL_ID')
        self.compartment_id = os.getenv('OCI_COMPARTMENT_ID')

        print(f"✅ OCI LLM initialized")
        print(f"   Endpoint: {endpoint}")
        print(f"   Model: {self.model_id[:50]}...")

    def invoke(self, prompt: str, temperature: float = 0) -> str:
        """Generate response using OCI Generative AI"""
        try:
            # Create chat detail and request objects separately
            chat_detail = oci.generative_ai_inference.models.ChatDetails()
            chat_request = oci.generative_ai_inference.models.CohereChatRequest()

            # Set chat request parameters
            chat_request.message = prompt
            chat_request.max_tokens = 2000
            chat_request.temperature = temperature if temperature > 0 else 0.1
            chat_request.frequency_penalty = 0
            chat_request.top_p = 0.9

            # Set serving mode
            chat_detail.serving_mode = oci.generative_ai_inference.models.OnDemandServingMode(
                model_id=self.model_id
            )
            chat_detail.chat_request = chat_request
            chat_detail.compartment_id = self.compartment_id

            # Execute chat request
            response = self.client.chat(chat_detail)

            # Extract response text
            response_text = response.data.chat_response.text.strip()

            return response_text

        except Exception as e:
            logger.error(f"❌ OCI LLM error: {e}")
            print(f"❌ OCI LLM error: {e}")
            raise
