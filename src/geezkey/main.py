"""Main entry point for GeezKey desktop application."""

import sys
from geezkey.app.window import create_application


def main() -> int:
    app = create_application()
    return app.run(sys.argv)


if __name__ == "__main__":
    sys.exit(main())
