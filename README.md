# Integración de Inventario Spoolman para Odoo 19

## Visión General

Este módulo de Odoo 19 (`Integrating Spoolman inventory into Odoo`) proporciona una sincronización entre el inventario de productos de Odoo y el sistema de gestión de filamentos [Spoolman](https://github.com/Donkie/Spoolman). Está diseñado para gestionar bobinas de filamento como números de lote individuales, asegurando que el peso restante se mantenga actualizado en ambos sistemas.

## Características Principales

- **Sincronización de Entidades**: Mapeo de spoolman a odoo.
- **Configuración Centralizada**: Configuración de la URL y el tiempo de actualización de productos.
- **Sincronización de Peso**: Botón de acción en producto para sincronizar los productos desde Spoolman a Odoo.
- **Ajuste en Fabricación**: Corrección automática de inventario al finalizar una orden de producción.

## Instalación

### Opción 1: Instalación manual
1.  Clonar o descargar este repositorio en el directorio de addons de su instalación de Odoo 19.
2.  Reiniciar el servidor de Odoo.
3.  Ir a la aplicación **Aplicaciones** (o **Módulos**).
4.  Buscar "Spoolman Inventory Integration" e instalar el módulo.

### Opción 2: Importación de archivo .zip
1.  Descargar el repositorio como un archivo `.zip`.
2.  Ir a **Aplicaciones** y seleccionar **Importar Módulo**.
3.  Subir el archivo `.zip` y pulsar **Instalar**.

## Configuración

1.  Navegar a **Inventario** -> **Configuración** -> **Ajustes**.
2.  Buscar la sección **Spoolman**.
3.  Introducir la **URL de Spoolman** (ej. `http://localhost:7912`).
4.  Introducir el **Tiempo de actualización** (por defecto 5 minutos).
5.  Guardar los cambios.

## Uso

### 1. Gestión de Bobinas (Lotes/Series)

1.  Los productos de bobinas se crean y actualizarán según el tiempo establecido en la configuración.
2.  Esta acción disparará la creación y actualización de `productos` en Odoo.
3.  Se puede forzar la sincronización de un producto concreto con su bobina mediante el botón "Sincronizar Bobina".

### 2. Fabricación y Consumo

Cuando se confirma una Orden de Producción (**Marcar como hecho**):

1.  Odoo realiza el consumo teórico de materiales.
2.  El sistema consulta a Spoolman el peso restante real de las bobinas utilizadas.
3.  Se realiza un **Ajuste de Inventario** automático para igualar el stock de Odoo con el peso real de Spoolman.

## Mapeo de Datos

| Odoo Model         | Odoo Field         | Spoolman Model | Spoolman Field     | Sincronización     |
| :----------------- | :----------------- | :------------- | :----------------- | :----------------- |
| `res.partner`      | `spoolman_id`      | `vendor`       | `id`               | Bidireccional (ID) |
| `product.template` | `spoolman_id`      | `spool`        | `id`               | Bidireccional (ID) |
| `product.template` | `name`             | `filament`     | `name`             | Spoolman -> Odoo   |
| `stock.lot`        | `spoolman_id`      | `spool`        | `id`               | Bidireccional (ID) |
| `stock.lot`        | `name`             | `spool`        | `lot_nr`           | Odoo -> Spoolman   |
| `stock.lot`        | `remaining_weight` | `spool`        | `remaining_weight` | Spoolman -> Odoo   |
