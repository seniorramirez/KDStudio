# Implementar un efecto para el cliente «{{cliente}}»

Carpeta temporal:
- `contexto/efecto.json`: el efecto pedido. `contexto/referencias/`: fotogramas de donde sale.
- `contexto/guia-motor.md`: lo que el montaje ya hace. `contexto/motor/`: código del motor (solo lectura).
- `editar/efectos/`: aquí, y solo aquí, puedes crear código nuevo.

Primero comprueba si el efecto ya se puede conseguir con las opciones existentes. Si es así, `soporte` = «existente», no
escribas código y explica en `como_usarlo` qué poner en los archivos del montaje.

## Formato del código (motor «{{motor}}»)
{{formato}}

El código se revisa y lo aprueba el usuario antes de ejecutarse. Debe ser corto y legible, sin acceso a la red, sin leer
ni escribir archivos y sin ejecutar procesos.

Si el efecto es un movimiento de cámara o una transición interna del montaje que no encaja en ese formato,
`soporte` = «no_soportado» y explica la alternativa más cercana.

## Pedido del usuario

{{pedido}}

## Respuesta
`resumen`, `soporte`, `como_usarlo` (instrucciones precisas, con un ejemplo JSON de sus datos, que se guardarán para los
siguientes ajustes) y `preguntas`.
