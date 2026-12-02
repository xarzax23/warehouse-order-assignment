# Asignación de pedidos de almacén — Programación por restricciones (OR-Tools CP-SAT)

Motor de optimización que asigna automáticamente líneas de pedido de almacén a equipos de preparadores
(«colas»), liberando primero lo urgente y lo crítico para producción sin sobrecargar a ningún equipo.
Es una reimplementación genérica y anonimizada de un sistema que funcionó en un almacén real;
**todos los datos de este repositorio son sintéticos.**

## Problema

Cada mañana hay cientos de líneas pendientes. Cada cola tiene una carga máxima, los canales de expedición
tienen capacidad limitada y algunos pedidos alimentan máquinas de producción que esperan el material en
un orden planificado. Decidirlo a mano es lento e inconsistente.

## Solución

Un modelo CP-SAT decide qué pedidos liberar y a qué grupo de canales:

* maximiza la **prioridad ponderada** de los pedidos liberados (opcionalmente + nº de líneas),
* límites duros de carga por cola (carga actual + nueva ≤ límite; overbooking opcional),
* capacidad de volumen por grupo de canales,
* bonus **por máquina normalizado** para respetar la secuencia planificada de producción,
* **sub-bonus por antigüedad** para desempatar pedidos de stock,
* resolución opcional **en dos fases**: urgentes primero, resto con la capacidad sobrante.

## Uso rápido

```bash
pip install -r requirements.txt
python run_demo.py
python run_demo.py --mode LINES --overbooking 15
pytest -q
```

Más detalle en [README.md](README.md) y en la carpeta [`docs/`](docs): arquitectura, evaluación por
comparación de pares (Tau de Kendall normalizada) y diseño de agentes de IA para desarrollo y operación.
