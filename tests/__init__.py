import os

# Tests describe production behaviour unless a test sets the environment itself, so a staging
# checkout (config "environment": "staging", NEWSREEL_ENV=staging) runs the same suite.
os.environ['NEWSREEL_ENV'] = 'production'
# Connecting an account in a test must not start a background import of its past posts.
os.environ['NEWSREEL_IMPORT_ON_CONNECT'] = '0'
