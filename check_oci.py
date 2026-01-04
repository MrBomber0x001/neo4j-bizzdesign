import oci

print(f"OCI SDK Version: {oci.__version__}")
print("\nGenerative AI Inference Models:")

try:
    import oci.generative_ai_inference.models as models
    print("\nAll available classes:")
    for name in sorted(dir(models)):
        if not name.startswith('_'):
            print(f"  - {name}")

    print("\nChat-related classes:")
    for name in dir(models):
        if 'chat' in name.lower():
            print(f"  ✓ {name}")

except Exception as e:
    print(f"Error: {e}")
