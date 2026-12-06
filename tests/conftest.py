import os

# Tests share one in-memory limiter per process; without this every test after
# the tenth login from the test client would get a 429.
os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ.setdefault("RATE_LIMIT_ENABLED", "false")
