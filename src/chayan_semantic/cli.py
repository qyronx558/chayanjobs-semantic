"""Command line: `run` does everything, the other commands are its separate steps."""

import argparse
import logging
import sys

import uvicorn

from chayan_semantic.api.app import create_app
from chayan_semantic.config import ConfigurationError, Settings, get_settings
from chayan_semantic.services.embedder import E5Embedder
from chayan_semantic.services.index_service import EmptySourceError, index_website
from chayan_semantic.services.search_service import IndexNotReadyError, SearchRequest, SearchService
from chayan_semantic.services.snapshot_store import create_store

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8100


def main() -> None:
    arguments = _parse_arguments()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    try:
        _dispatch(arguments, get_settings())
    except (ConfigurationError, EmptySourceError) as error:
        sys.exit(f"Error: {error}")


def _parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="chayan-semantic", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("index", help="read the website database and publish a new index if it changed")
    for name, summary in (("serve", "answer searches"), ("run", "update the index, then answer searches")):
        command = commands.add_parser(name, help=summary)
        command.add_argument("--host", default=DEFAULT_HOST)
        command.add_argument("--port", type=int, default=DEFAULT_PORT)
    commands.add_parser("search", help="try one query in the terminal").add_argument("query", nargs="+")
    return parser.parse_args()


def _dispatch(arguments: argparse.Namespace, settings: Settings) -> None:
    embedder = E5Embedder(settings.model_dir)
    if arguments.command in ("index", "run"):
        _index(settings, embedder)
    if arguments.command in ("serve", "run"):
        app = create_app(settings, SearchService(create_store(settings), embedder))
        uvicorn.run(app, host=arguments.host, port=arguments.port)
    if arguments.command == "search":
        _print_results(SearchService(create_store(settings), embedder), " ".join(arguments.query))


def _index(settings: Settings, embedder: E5Embedder) -> None:
    published = index_website(settings, embedder)
    logging.info("Published %s", published) if published else logging.info("Index is already up to date")


def _print_results(service: SearchService, query: str) -> None:
    service.refresh()
    try:
        result = service.search(SearchRequest(query)).result
    except IndexNotReadyError:
        raise ConfigurationError("There is no index yet. Run `chayan-semantic index` first") from None
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    print(f"{result.total} results")
    for hit in result.hits:
        print(f"{hit.score:.2f}  {hit.document.kind:<12} {hit.document.title}")
