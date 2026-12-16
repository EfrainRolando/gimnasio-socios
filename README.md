# 🏋️ Socios del gimnasio

**Una app simple para saber quién pagó la cuota del mes y quién falta.**

Nació de un problema real: llevar las cuotas de unas 50 personas en una planilla, mes a mes, sin perder el hilo. Ahora se resuelve en unos toques, desde el celular o la compu.

![Lista de socios con el estado de pago de cada uno](docs/imagenes/lista.png)

## ✨ Qué se puede hacer

- 👀 **Ver todo de un vistazo:** quién está al día, quién debe y a quién se le venció el plazo.
- 💵 **Registrar un pago en segundos:** el mes, el precio y la fecha ya vienen completos.
- 🔎 **Encontrar a cualquiera** por nombre, DNI o teléfono, aunque falte un acento.
- 📅 **Empezar cada mes de cero**, sin perder el historial de pagos.
- 📊 **Traer la lista desde Excel** y descargarla cuando haga falta.
- 👋 **Dar de baja sin borrar nada:** si la persona vuelve, su historial sigue ahí.

## 📱 Pensada para el celular

<img src="docs/imagenes/celular.png" alt="Menú de inicio y lista de socios en el celular" width="600">

## 🔒 Los datos, cuidados

Se trata de información de personas, así que nada se ve sin iniciar sesión y cada usuario accede solo a sus propios socios. Tras varios intentos fallidos, el ingreso se bloquea por un rato, y todos los días se guarda una copia de seguridad cifrada.

*Las personas que aparecen en las imágenes son inventadas.*

## 🛠️ Hecha con

Python · Django · PostgreSQL · Bootstrap · Vercel · Neon

¿Querés ver cómo funciona por dentro o correrla en tu compu? Está todo en la [guía de desarrollo](docs/DESARROLLO.md).

---

Desarrollada por [Efrain Rolando](https://github.com/EfrainRolando)
