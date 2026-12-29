import os

# Tests never send traces.
os.environ["LANGFUSE_TRACING_ENABLED"] = "false"
