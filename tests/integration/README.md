# Integratietests

End-to-end over de hele stack (PostgreSQL, backend met scheduler, frontend-proxy, MCP-server,
back-up en herstel). Ze draaien in een **aparte, tijdelijke** Compose-stack
(`financeos-it`, poorten 15432/18000/13000, tijdelijke import- en back-upmappen) met
willekeurige secrets en **uitsluitend fictieve gegevens**; je eigen stack en data blijven
onaangeroerd.

```bash
./scripts/integration-test.sh          # bouwt, start, test en ruimt alles op (~2-4 min)
```

Vereist: Docker, uv (backend-venv voor pytest) en Node.js 22 (MCP-server).
