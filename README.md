# Leo Descriptor

**Autor:** Ricardo Domínguez
**Versión:** 1.0
**Requiere:** NVDA 2026.1 o una versión superior

Leo Descriptor es un complemento de NVDA que, con la ayuda de Leo, una
inteligencia artificial, puede describir cualquier tipo de imagen en tu
computadora, ya sea de pantalla completa, imagen enfocada, cargándola de la
biblioteca, tomando una fotografía con la cámara en el momento o leyendo un
documento, hoja, billete o recibo con la cámara, sin guardar la fotografía en
la computadora.

Permite conversar con Leo sobre cada imagen, preguntarle por voz dentro del
chat, adjuntar más imágenes al mismo chat, elegir el nivel de detalle de las
respuestas y guardar el historial de conversaciones.

Funciona por internet con Gemini, de Google, usando una clave gratuita de
Google AI Studio. Cada persona usa su propia clave; ninguna clave viene dentro
del complemento.

## Tipos de descripción

- **Corto:** breve, de dos o tres oraciones, solo lo principal.
- **Normal:** descripción completa de unos dos párrafos, con apariencia, ropa,
  expresiones, acciones, colores, fondo y todo el texto visible.
- **Detallado:** súper detallado, mucho más largo que Normal, recorriendo todo
  paso a paso sin escatimar ni resumir.

En la configuración se elige el *Tipo de descripción por defecto (ajustable en
cada chat)* con el que empieza cada descripción nueva.

## Instalación

1. Descarga `leo-descriptor-1.0.nvda-addon` desde la página de versiones
   (Releases) de este repositorio.
2. Ábrelo con Enter.
3. NVDA pregunta si quieres instalarlo. Dale Sí.
4. Reinicia NVDA cuando te lo pida.

## Crear tu clave gratuita de Google

No necesitas tarjeta para el nivel gratuito.

1. Entra a Google AI Studio: https://aistudio.google.com/apikey
2. Inicia sesión con tu cuenta de Google.
3. Busca el botón para crear una clave de API y dale Enter.
4. Copia la clave completa.
5. En NVDA presiona NVDA + Control + Shift + A.
6. Pega la clave en el primer cuadro.
7. Con Tab llega a *Cargar modelos disponibles* y dale Enter.
8. Elige tu modelo. Los que dicen «sirve para describir, gratuito» son los
   seguros.
9. Si quieres, prueba el modelo con el botón *Probar modelo*.
10. Dale *Guardar*.

> **Aviso de privacidad:** en el nivel gratuito, Google puede usar lo que
> mandes para mejorar sus productos. Imágenes muy privadas, mejor no
> mandarlas. Las imágenes, fotografías y grabaciones de voz se envían por
> internet a Gemini para describirlas o transcribirlas. La fotografía de la
> cámara y la grabación de voz no se guardan como archivo en tu computadora.

## Comandos

| Comando | Acción |
| --- | --- |
| NVDA + Control + Shift + X | Leo describe toda la pantalla. |
| NVDA + Control + Shift + C | Leo describe la imagen o zona enfocada, donde estés con tus flechas o tu ratón. |
| NVDA + Control + Shift + V | Abre tu biblioteca para elegir una imagen y describirla. |
| NVDA + Control + Shift + B | Toma una fotografía con la cámara y Leo la describe. La fotografía no se guarda en tu computadora. |
| NVDA + Control + Shift + S | Lee un documento, una hoja, un billete o un recibo con la cámara, de forma ordenada. |
| NVDA + Control + Shift + A | Abre la configuración. |
| NVDA + Control + Shift + E | Manda la imagen al chat que espera. Solo funciona cuando un chat está esperando imagen; si no, no responde. |

## El chat con Leo

Al describir una imagen se abre el chat. Arriba está la conversación: primero
lo que dijo Leo, después lo que preguntaste tú y lo que respondió Leo. Con
flecha arriba y abajo la recorres. NVDA anuncia automáticamente cada
respuesta nueva de Leo.

- Con Tab llegas al cuadro para preguntar más sobre la imagen. Escribe tu
  pregunta y dale Enter, o pulsa Control + T para enviarla.
- Pregunta por voz con Control + R. Leo anuncia: «Escuchando. Pulsa Control
  más R para enviar.» Habla y pulsa otra vez Control + R: tu voz se transcribe
  y la pregunta se envía directamente a Leo. Con Control + Shift + R cancelas
  la grabación y no se envía nada.
- Adjunta otra imagen al mismo chat con Control + B: pantalla completa,
  imagen enfocada, biblioteca, fotografía con la cámara o documento o billete
  con la cámara. Con Escape regresas al chat sin elegir nada.
- Con Tab llegas a *Respuestas*, para elegir Corto, Normal o Detallado solo
  para ese chat.

## Configuración

NVDA + Control + Shift + A abre la configuración. Ahí pones tu clave de
Google, eliges si la descripción se copia automáticamente al portapapeles,
eliges el *Tipo de descripción por defecto (ajustable en cada chat)*, eliges
la *Cámara para fotografías* (Automática recomendada, o una cámara en concreto
si tienes varias; las virtuales se marcan como virtuales), cargas todos los
modelos de Gemini disponibles y eliges libremente el que quieras usar. Cada
modelo dice si sirve para describir y si es gratuito o puede cobrar. El botón
*Probar modelo* comprueba que el modelo elegido responde.

## Historial

En la configuración está el botón *Ver historial de conversaciones*. Cada chat
nace con un nombre súper cortito de lo que describe Leo, por ejemplo «Mujer
joven con vestido», más la fecha y hora exactas en que empezó. Puedes buscar
en el historial, abrir un chat con Enter y seguir preguntándole a Leo,
renombrarlo o eliminarlo con Shift + F10 o la tecla de aplicaciones, y vaciar
el historial completo.

## Licencia

Ver el archivo `LICENSE` de este repositorio.


La parte de Leo Descriptor que usa la API de NVDA, y el código que se suba a este repositorio, se licencian bajo la GNU General Public License, versión 2 o (a tu elección) cualquier versión posterior (GPL-2.0-or-later). Ver el archivo [LICENSE](LICENSE).

El código fuente se subirá a este repositorio para su revisión. Ninguna clave de API viene incluida ni se publicará aquí: cada persona usa su propia clave gratuita de Google AI Studio, guardada solo en su equipo. El archivo `.gitignore` excluye claves y secretos para evitar publicarlos por error.
