# EasyRig 0.8.5

Addon para generar un esqueleto humano desde referencias anatómicas. Blender 4.5 o superior. UI en español, en **Vista 3D → barra lateral (N) → EasyRig**.

## Instalación

En Blender: **Edit → Preferences → Get Extensions → menú de la esquina superior derecha → Install from Disk**, selecciona `dist/easyrig-0.8.5.zip` y habilita EasyRig.

## Detección automática de dedos

En Modo Objeto, coloca codo y muñeca y pulsa **Detectar dedos desde la muñeca**. No necesita bases ni puntas manuales. Analiza las conexiones y distancias sobre la superficie de la mano y busca cinco ramas distales persistentes; contempla que el pulgar se bifurque antes que los demás dedos. Con simetría analiza L y refleja los huesos al generar. Sin simetría exige detectar ambas manos antes de modificar las referencias.

Cuando encuentra cinco ramas, activa **Cinco dedos individuales** y **Usar articulaciones de dedos editables**. Genera círculos temporales para base, nudillos estimados y punta; en **Revisar / colocar puntos de dedos** puedes recolocarlas mediante el panel o con **Editar círculos** y arrastrarlas. Los metacarpianos y las falanges se crean al pulsar **Crear esqueleto**. Repetir la detección recalcula las referencias de los dedos; se puede deshacer con Ctrl+Z.

Los dedos deben ser prolongaciones distinguibles conectadas a la palma. Una mano abierta y con separación facilita el análisis. Puños, dedos fusionados o tocándose, guantes sin separación, piezas desconectadas, accesorios y mallas poco detalladas pueden impedirlo. Si no encuentra exactamente cinco ramas válidas, avisa y conserva las referencias anteriores. Los nombres se estiman por posición respecto al pulgar y las articulaciones por recorrido de la superficie: revisa siempre ambos, especialmente con dedos cruzados o curvas pronunciadas. La detección no garantiza posiciones anatómicas exactas.

Para colocar solo base y punta a mano, activa **Cinco dedos individuales**, despliega **Revisar / colocar puntos de dedos** y desactiva **Usar articulaciones de dedos editables**. Las falanges vuelven a repartirse uniformemente.

El modo predeterminado **Articulaciones** pide pelvis, base de la cabeza (unión con cuello), hombro, codo, muñeca, rodilla y tobillo: **7 puntos con simetría, 12 sin ella**. Marca el centro de la articulación del hombro, no la axila ni la hombrera de la ropa. Marca muñeca y tobillo en la unión de los miembros, no en la palma ni la planta del pie.

La parte alta del esternón y la raíz de las clavículas se estiman a partir del punto medio entre los hombros, ligeramente por encima. Mover los hombros modifica directamente esa altura; ya no depende de la antigua proporción entre pelvis y centro de cabeza. El cuello se reparte entre el pecho alto y la base de la cabeza. Muñeca y tobillo se respetan como orígenes de mano y pie. El tobillo es la unión entre pierna y pie, nunca un marcador de talón ni de planta.

Desde 0.5, las manos básicas tienen una palma (`hand`) y dos huesos para los dedos agrupados (`fingers.01/02`). La longitud y el recorrido se estiman sobre los vértices cercanos a la muñeca, siguiendo la prolongación del antebrazo. El pie va del tobillo al antepié (`foot`) y añade un hueso hasta la punta (`toes`). En modo básico, ambos extremos se ajustan a la geometría cercana. Si no hay suficiente geometría fiable, usa proporciones de respaldo y avisa. Manos muy dobladas, puños, accesorios o partes pegadas pueden requerir ajuste manual. La coronilla y las caderas siguen siendo aproximaciones.

Los dedos añaden referencias opcionales. **Detalladas** mantiene el control manual de los extremos y el torso. Al actualizar desde 0.3 se conservan pelvis, codos y rodillas; hay que marcar la base de la cabeza, los hombros, las muñecas y los tobillos. Los antiguos centros de cabeza/mano/pie no se reinterpretan como articulaciones. Las armaduras existentes no cambian: genera una nueva para usar el nuevo cálculo.

## Uso

1. Coloca al personaje en pose A o T, con Z local hacia arriba, X local hacia los lados y el frente hacia −Y o +Y. El plano de simetría es X=0 del objeto seleccionado: el origen debe estar en el plano medio. No hace falta aplicar sus transformaciones.
2. En Modo Objeto selecciona la **Malla humana** en el panel. Las referencias pertenecen a esa malla; completa el proceso antes de cambiar de personaje. Esta versión mantiene un solo juego de referencias por escena.
3. Activa simetría para marcar solo el lado **L (+X local)**. Sin simetría, marca ambos lados. Activa dedos antes de colocar las referencias si quieres incluirlos.
4. Pulsa **Colocar articulaciones**. La vista se orienta al frente local y encuadra el personaje. Haz clic sobre la silueta para cada punto siguiendo la cabecera; también puedes mantener pulsado y arrastrar antes de soltar. El clic define X/Z y el addon calcula Y en el centro del espesor de esa parte de la malla. La rueda amplía; Shift+botón central desplaza la vista. Esc termina conservando los puntos confirmados. Cada fila permite recolocar un punto. El cursor 3D no interviene. Con simetría puedes marcar cualquier lado: el punto se refleja al lado L (+X) y los centrales se proyectan al plano medio.
5. Las referencias se dibujan como círculos de color en pantalla, sin objetos ni nombres en la escena. **Editar círculos** permite seleccionarlos y arrastrarlos; Esc termina la edición. El botón del ojo muestra u oculta la superposición. Los colores distinguen los dedos y el amarillo indica el punto activo. Las copias del lado simétrico son translúcidas. Revisa frente y perfil; en Opciones avanzadas puedes cambiar a Vista libre.
6. Pulsa **Crear esqueleto** la primera vez. A partir de ahí el botón pasa a **Actualizar armadura** y reutiliza el mismo objeto y sus datos. Con **Actualizar al corregir** activo, al soltar un marcador o repetir la detección se actualizan los huesos existentes. Las coordenadas de los marcadores mandan sobre los huesos que gestiona EasyRig; los cambios manuales de esos huesos se reemplazan al actualizar. Los huesos extra y las restricciones del usuario se conservan. Puedes elegir la armadura en Opciones avanzadas; usa una armadura creada por EasyRig para este personaje. Compartir los datos de armadura con otro objeto bloquea la actualización hasta hacerlos independientes.
7. Con IK, entra en Modo Pose y mueve `foot_IK.L/R`; mueve `knee_pole.L/R` para orientar las rodillas. Rotar el control del pie también rota el pie. Los controles no deforman la malla. Las piernas casi rectas usan el frente local como dirección de flexión de respaldo.

## Alcance

- Pelvis, columna, pecho, cuello, cabeza, clavículas, brazos, manos, muslos, piernas y pies.
- Dedos agrupados por defecto: palma y dos huesos para flexionar el conjunto. Activa **Cinco dedos individuales** para obtener un metacarpiano y tres falanges por dedo (dos falanges para el pulgar), con referencias de base y punta. Las articulaciones iniciales se reparten uniformemente; requieren ajuste en dedos curvos y proporciones distintas.
- Pies con hueso independiente para los dedos agrupados.
- IK opcional de dos huesos en piernas, sin estiramiento y con controles de rodilla.
- No incluye cara, pesos automáticos, vinculación de malla, controles de manos, conmutación IK/FK ni reconocimiento anatómico completo. La detección de dedos es geométrica y requiere revisión.
- Crear huesos no mueve ni deforma al personaje hasta que lo vincules a la armadura y le asignes pesos por separado.

## Centro de las secciones

El modo predeterminado **Frontal · profundidad automática** busca intervalos cerrados dentro de la malla a lo largo de Y local y elige el centro del intervalo más próximo a la profundidad de la pelvis. Rechaza profundidad excesiva, puntos fuera de la silueta y alturas incompatibles con la referencia en pose A/T. Los puntos antiguos fuera del personaje vuelven a aparecer como pendientes. Antes de generar un rig básico vuelve a validar los puntos, incluidas las referencias movidas a mano. Son límites amplios proporcionales a la altura de la malla, no reconocimiento anatómico. En personajes con poses extremas o accesorios muy grandes conviene usar referencias detalladas.

En **Opciones avanzadas** puedes elegir **Vista libre** y el frente local. En vista libre, **Clic al centro del espesor** empareja la superficie de entrada y la siguiente salida próxima sobre el rayo de la vista. Es una estimación; puede fallar en superficies abiertas, normales invertidas, ropa superpuesta y geometría solapada. La colocación frontal exige un espesor cerrado en el punto marcado.

**Centrar secciones tubulares** corta la malla evaluada por planos perpendiculares al eje aproximado del miembro y calcula el centroide de área del contorno cerrado más cercano. Se aplica a codos, rodillas y los tres primeros puntos de cada cadena de dedos. Las referencias visibles se conservan; el ajuste se aplica a los huesos generados. No es una extracción completa del eje medial. Muñecas, hombros, caderas y tobillos se toman de las referencias.

Si una sección no tiene un contorno cerrado válido cercano, conserva el punto original y muestra un aviso. El desplazamiento del centrado está limitado por la altura y la longitud del miembro para evitar saltos a otros contornos. Revisa siempre el resultado con dedos separados y malla cerrada. Ropa, dedos unidos, zonas cóncavas, topología degenerada y secciones en uniones requieren corrección manual. El método recorre la malla por sección; modelos muy densos pueden tardar.

## Desarrollo y validación

Código en `easyrig/`. Prueba de integración:

```powershell
& 'C:\Program Files\Blender Foundation\Blender 4.5\blender.exe' --background --factory-startup --python-exit-code 1 --python tests/blender_smoke.py
```

Comprueba registro, generación, simetría, cadenas de dedos, postura inicial con IK, seguimiento del objetivo, centro de sección, conservación de muñecas/tobillos y altura del pecho al mover los hombros. Comprueba también clics frontales en mallas desplazadas, rechazo de profundidades incoherentes y validación antes de crear armaduras. La colocación por clic y arrastre se comprobó manualmente en Blender 5.3 con la versión 0.3; los nuevos puntos usan el mismo mecanismo.

Referencia de API usada para las intersecciones de clic: [Blender BVHTree](https://docs.blender.org/api/current/mathutils.bvhtree.html).

Licencia: GPL-3.0-or-later.

## Cambios de 0.7

Con dedos individuales, `hand.L/R` ocupa aproximadamente la mitad de la palma estimada anterior. Las cadenas detectadas se prolongan hacia la palma desde la bifurcación geométrica, y sus articulaciones se redistribuyen a lo largo de toda la longitud. Es una corrección proporcional del comienzo de la falange proximal, no una identificación exacta del nudillo. El metacarpiano del pulgar comienza más cerca de su unión con la palma, en vez de casi en la muñeca.

La preparación usa tres pasos: **Colocar**, **Dedos**, **Crear esqueleto**. No crea empties. Las coordenadas se conservan internamente para poder volver a editar, pero los círculos se ocultan al generar y no aparecen en renders. Los antiguos empties etiquetados de EasyRig se convierten en datos internos al actualizar o abrir un archivo antiguo; se retiran únicamente esos objetos auxiliares. Las armaduras anteriores se conservan.

## Cambios de 0.8

La detección combina ramas de superficie con un modelo de mano abierta: estima el plano de distribución, ordena índice/medio/anular/meñique, separa sus recorridos laterales y limita las desviaciones fuera del plano. El pulgar se trata como una rama aparte. Es una regularización para poses A/T, no una solución para manos cerradas o dedos realmente cruzados. Las puntas y los nudillos pueden desplazarse respecto a la detección bruta; revisa el ajuste a la malla.

Las articulaciones detectadas o corregidas ya no pasan por un segundo centrado independiente al generar, que podía moverlas a un dedo vecino. Las correcciones manuales se respetan y no se fuerzan de nuevo al plano al actualizar. EasyRig recuerda qué huesos y restricciones le pertenecen: al cambiar opciones elimina solo sus huesos obsoletos y evita duplicar IK. Actualizar cambia la postura de reposo; si ya hay animación o pesos conviene revisar el resultado de la deformación.

## Curvatura de dedos en 0.8.1

El plano de la palma se utiliza para ordenar las cadenas y limitar únicamente la deriva lateral hacia un dedo vecino. Ya no se proyectan los nudillos a un plano ni se reparte longitudinalmente una cadena recta: las falanges conservan la profundidad y la curvatura detectadas sobre la malla. El pulgar conserva también su flexión. Los metacarpianos mantienen su distribución en abanico y las referencias corregidas manualmente siguen respetándose al actualizar.

## Edición libre en 0.8.2

**Editar círculos** entra sin punto activo ni secuencia. Pasa el ratón para resaltar un círculo y arrástralo directamente, en cualquier orden, incluidos los círculos simétricos translúcidos. Al soltar, actualiza el rig y vuelve a esperar otra selección. Un clic fuera de los círculos no coloca ni modifica nada. La rueda y el botón central permiten navegar mientras editas. **Colocar articulaciones** sigue siendo el recorrido guiado para puntos pendientes. Esc sale del modo de edición.

## Corrección libre en 0.8.3

En **Editar círculos**, el arrastre es libre en el plano de la vista y mantiene la profundidad inicial del marcador respecto a esa vista. No hace raycast contra la malla, no centra secciones, no limita la posición por anatomía ni proyecta el punto al plano central. Mantiene el desplazamiento del clic dentro del círculo para que no salte al empezar. Orbita la vista y arrastra de nuevo para corregir otra dimensión. Los círculos simétricos editan el punto fuente por reflexión, sin recortar sus coordenadas.

Las referencias movidas a mano quedan marcadas internamente como manuales. Al actualizar, no se recentran ni se someten a los límites anatómicos de la colocación inicial. El rig se sigue actualizando al soltar. Una configuración degenerada, como dos articulaciones coincidentes, puede impedir generar un hueso, pero el marcador se conserva donde lo has dejado. La colocación inicial guiada y **Detectar los cinco dedos** mantienen sus métodos automáticos; repetir la detección sustituye las correcciones manuales de dedos.

## Varios personajes en 0.8.4

Los marcadores, sus correcciones manuales, las opciones de preparación y la armadura asignada se guardan por personaje. Vaciar **Personaje** oculta los círculos inmediatamente y deja el panel sin referencias activas. Elegir otra malla carga únicamente su preparación; si es nueva, empieza sin puntos ni armadura. Al volver al personaje anterior se recuperan sus referencias y su rig. Cambiar de personaje también termina cualquier arrastre activo para evitar escribir en el conjunto equivocado. Al actualizar desde versiones anteriores, se utiliza la etiqueta del rig para recuperar el propietario de los puntos globales, cuando está disponible.

## Controles de rodilla en 0.8.5

Los controles `knee_pole.L/R` se generan siempre delante del personaje según **Frente local**. Una pequeña desviación posterior de la rodilla ya no coloca el control detrás. Se conserva el plano de flexión cuando resulta útil y se usa el frente como referencia en piernas rectas o con desviación lateral. El ángulo del polo IK se recalibra para conservar la postura de reposo al cambiar su posición. Se comprueba con ambos frentes, ambas piernas y personajes rotados.
