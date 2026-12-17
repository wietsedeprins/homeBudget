"""Alle effectieve API-routes van de app opsommen.

Vanaf FastAPI 0.168 staan routes uit ``include_router`` niet meer als ``APIRoute`` in
``app.routes`` maar achter ``_IncludedRouter``-objecten; deze helper haalt ze op zodat
bewakingstests (aanmelden verplicht, geen betaalroutes) ze echt allemaal zien.
"""

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any

from fastapi import FastAPI
from fastapi.routing import APIRoute


@dataclass(frozen=True)
class RouteInfo:
    path: str
    methods: frozenset[str]
    dependency_calls: frozenset[Callable[..., Any]]


def _calls(dependant: Any) -> set[Callable[..., Any]]:
    found: set[Callable[..., Any]] = set()
    for dep in dependant.dependencies:
        if dep.call is not None:
            found.add(dep.call)
        found |= _calls(dep)
    return found


def api_routes(app: FastAPI) -> Iterator[RouteInfo]:
    for route in app.routes:
        if isinstance(route, APIRoute):
            items = [route]
        elif hasattr(route, "effective_route_contexts"):
            items = list(route.effective_route_contexts())
        else:
            continue  # docs/openapi
        for item in items:
            yield RouteInfo(
                path=item.path,
                methods=frozenset(item.methods or ()),
                dependency_calls=frozenset(_calls(item.dependant)),
            )
