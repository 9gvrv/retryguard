"""Support invocation with python -m retryguard."""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
