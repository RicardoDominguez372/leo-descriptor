Leo Descriptor 1.0
Autor: Ricardo Domínguez

Leo es una inteligencia artificial que describe imágenes en tu computadora:
la pantalla completa, la imagen enfocada, una imagen cargada de tu biblioteca
una fotografía tomada con la cámara en el momento, o un documento,
hoja, billete o recibo leído con la cámara.
Funciona por internet con Gemini, de Google. Requiere NVDA 2026.1 o una versión superior.

QUÉ HACE
Leo describe con precisión en tres tipos de descripción, con una
diferencia clara entre ellos: Corto es breve, de dos o tres oraciones
con solo lo principal; Normal es una descripción completa de unos dos
párrafos, con apariencia, ropa, expresiones, acciones, colores, fondo
y todo el texto visible; y Detallado es súper detallado, mucho más
largo que Normal, recorriendo todo paso a paso sin escatimar ni resumir. En la configuración puedes elegir el Tipo de descripción por defecto (ajustable en cada chat), Corto, Normal o Detallado, con el que
empezará cada descripción nueva. Queda guardado. También puedes conversar con Leo sobre cada imagen, preguntarle por voz
dentro del chat, adjuntar más imágenes al mismo chat y guardar el
historial de conversaciones.

INSTALAR
1. Abre el archivo leo-descriptor-1.0.nvda-addon con Enter.
2. NVDA te pregunta si quieres instalarlo. Dale Sí.
3. Reinicia NVDA cuando te lo pida.

CREAR TU CLAVE GRATUITA DE GOOGLE
No necesitas tarjeta para el nivel gratuito.
1. Entra a Google AI Studio: https://aistudio.google.com/apikey
2. Inicia sesión con tu cuenta de Google.
3. Busca el botón para crear una clave de API y dale Enter.
4. Copia la clave completa.
5. En NVDA presiona NVDA más Control más Shift más A.
6. Pega la clave en el primer cuadro.
7. Con Tab llega a Cargar modelos disponibles y dale Enter.
8. Elige tu modelo. Los que dicen "sirve para describir, gratuito" son los seguros.
9. Si quieres, prueba el modelo con el botón Probar modelo.
10. Dale Guardar.

Ojo: en el nivel gratuito, Google puede usar lo que mandes para mejorar
sus productos. Imágenes muy privadas, mejor no mandarlas.

COMANDOS
NVDA más Control más Shift más X: Leo describe toda la pantalla.
NVDA más Control más Shift más C: Leo describe la imagen o zona enfocada,
donde estés con tus flechas o tu ratón.
NVDA más Control más Shift más V: abre tu biblioteca para elegir
una imagen y describirla.
NVDA más Control más Shift más B: toma una fotografía con la cámara
y Leo la describe. La fotografía no se guarda en tu computadora.
NVDA más Control más Shift más S: lee un documento, una hoja, un
billete o un recibo con la cámara, de forma ordenada.
NVDA más Control más Shift más A: abre la configuración.
NVDA más Control más Shift más E: manda la imagen al chat que espera.
Solo funciona cuando un chat está esperando imagen; si no, no responde.

EL CHAT CON LEO
Al describir una imagen se abre el chat.
Arriba está la conversación: primero lo que dijo Leo, después lo que
preguntaste tú y lo que respondió Leo. La orden automática de
describir la imagen no se muestra. Con flecha arriba y abajo la recorres.
Con Tab llegas al cuadro para preguntar más sobre la imagen.
Escribe tu pregunta y dale Enter, o pulsa Control más T para enviarla.
También puedes preguntar por voz con Control más R, o con Tab hasta
Preguntar por voz (Control+R) y Enter. Suena un sonido corto y Leo
anuncia: "Escuchando. Pulsa Control más R para enviar." Habla y luego
pulsa otra vez Control más R, o Tab hasta Terminar y enviar (Control+R)
y Enter: suena otro sonido, tu voz se transcribe y la pregunta se envía
directamente a Leo, sin quedar escrita en el cuadro. Si te equivocas o
ya no quieres mandar nada, pulsa Control más Shift más R mientras
escucha: suena el sonido de cancelar, Leo anuncia "Grabación cancelada."
y no se envía nada.
Los botones del chat muestran su atajo: Enviar pregunta (Control+T),
Preguntar por voz (Control+R) y Adjuntar imagen (Control+B).
La grabación no se guarda como archivo; para transcribirla sí se manda
por internet a Gemini, de Google. Si no tienes micrófono o Windows no
da permiso, Leo te lo anuncia. El permiso se revisa en Configuración,
Privacidad y seguridad, Micrófono.
NVDA anuncia automáticamente cada respuesta nueva de Leo.
Con Tab también llegas a Respuestas, para elegir Corto, Normal o Detallado.
Eso controla cómo responde Leo en ese chat. Cada chat nuevo empieza
con el tipo de descripción por defecto que elegiste en la configuración.
Aquí dentro puedes cambiarlo solo para ese chat, sin afectar a los demás.

FOTOGRAFÍA CON LA CÁMARA
Con NVDA más Control más Shift más B, Leo abre la cámara, espera un
momento para que se ajuste la luz, toma la fotografía y la describe
en el chat. También puedes tomarla desde Adjuntar imagen, dentro de
un chat, para seguir la misma conversación.
La fotografía no se guarda como archivo en tu computadora: queda solo
en la memoria mientras el chat está abierto, para que puedas seguir
preguntándole a Leo sobre ella, y se borra al cerrar el chat. En el
historial queda la conversación, pero no la fotografía; si reabres
ese chat después, Leo ya no verá la fotografía, solo lo que se dijo.
Ojo: para describirla, la fotografía sí se manda por internet a
Gemini, de Google, igual que las demás imágenes.
Si no tienes cámara, si otra aplicación la está usando o si Windows
no da permiso, Leo te lo anuncia con claridad. El permiso se revisa
en Configuración, Privacidad y seguridad, Cámara: el acceso a la
cámara debe estar activado y las aplicaciones de escritorio deben
poder usarla.
Si tu computadora tiene varias cámaras, Leo usa primero la real y
deja las virtuales para el final. Si una cámara devuelve el icono
de cámara bloqueada y hay otra, Leo prueba la siguiente. En la
configuración, en Cámara para fotografías, puedes dejar Automática
(recomendada) o elegir tú mismo cuál cámara usar; las virtuales se
marcan como virtuales.

ADJUNTAR OTRA IMAGEN AL MISMO CHAT
1. En el chat, pulsa Control más B, o Tab hasta Adjuntar imagen (Control+B) y dale Enter.
2. Elige: Describir pantalla completa, Describir imagen enfocada,
   Cargar una imagen de la biblioteca, Tomar una fotografía con la
   cámara o Leer un documento o billete con la cámara. Si lo abriste
   por accidente, pulsa Escape y regresas al chat sin elegir nada.
3. Si elegiste pantalla o enfocada, el chat se minimiza.
   Cambia de ventana con total libertad y enfócate donde quieras.
4. Ya enfocado, presiona NVDA más Control más Shift más E.
   La imagen se manda al chat, vuelves al chat y Leo la describe ahí mismo.
5. Si elegiste biblioteca, escoges la imagen.
6. Si elegiste la cámara, Leo toma la fotografía y la describe en el chat.
7. Si elegiste leer un documento o billete, Leo lo fotografía y lo
   lee ordenado en el chat.

CONFIGURACIÓN
NVDA más Control más Shift más A abre la configuración.
Ahí pones tu clave de Google, eliges si la descripción se copia
automáticamente al portapapeles, eliges el Tipo de descripción por defecto (ajustable en cada chat), Corto, Normal o Detallado, con el que
empezará cada descripción nueva, eliges la Cámara para fotografías
(Automática recomendada, o una cámara en concreto si tienes varias),
cargas todos los modelos de Gemini
disponibles y eliges libremente el que quieras usar.
Cada modelo dice si sirve para describir y si es gratuito o puede cobrar.
El botón Probar modelo comprueba que el modelo elegido responde.

LEER DOCUMENTOS Y BILLETES
Con NVDA más Control más Shift más S, Leo abre la cámara para leer un
documento, una hoja, un billete o un recibo. Ponlo frente a la cámara,
derecho y con buena luz, ocupando buena parte de la imagen.
Leo primero dice qué es. Si es un billete, dice su denominación y su
moneda; una fotografía no permite comprobar que un billete sea
auténtico. Si es un documento, transcribe todo su texto tal cual y en
orden, respetando títulos, párrafos y listas, y destaca fechas,
cantidades y totales. Si una parte no se distingue, lo dice sin
inventar el texto.
La fotografía del documento tampoco se guarda en tu computadora:
queda solo en la memoria mientras el chat está abierto, y para leerla
se manda por internet a Gemini, de Google.

HISTORIAL
En la configuración está el botón Ver historial de conversaciones.
Cada chat nace con un nombre súper cortito de lo que describe Leo,
por ejemplo "Mujer joven con vestido", más la fecha y hora exactas
en que empezó.
Arriba puedes buscar en el historial.
Con Enter abres un chat y puedes seguir preguntándole a Leo.
Con Shift más F10, o la tecla de aplicaciones, abres el menú contextual:
ahí puedes eliminar ese historial o renombrarlo.
Al renombrar solo cambia el nombre; la fecha y hora quedan intactas.
Con Tab llegas a Vaciar historial, y con otro Tab a Volver.
