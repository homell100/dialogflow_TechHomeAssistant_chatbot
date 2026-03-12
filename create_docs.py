"""
create_docs.py - Crea los PDFs que faltan en documentos/ para el RAG de TechHome.

Genera 3 archivos:
  - politica_devoluciones.pdf        → para intents devolucion.solicitar
  - manual_lavavajillas_ejemplo.pdf  → para consultas sobre lavavajillas
  - comparativa_modelos.pdf          → para comparar.productos
"""
import os
import fitz  # PyMuPDF

DOCS_DIR = r"d:\rep\herramientas_ia_clasic_proyecto\documentos"
FONT = "helv"
FONTSIZE = 11
MARGIN_X = 50
LINE_H = 16  # line height in points


def make_pdf(filename: str, pages_content: list[list[str]]) -> None:
    """Create a PDF with one or more pages of text lines."""
    doc = fitz.open()
    for lines in pages_content:
        page = doc.new_page(width=595, height=842)  # A4
        y = 60
        for line in lines:
            if line.startswith("##TITLE##"):
                text = line[9:]
                page.insert_text((MARGIN_X, y), text, fontname=FONT, fontsize=14, color=(0, 0, 0))
                y += LINE_H + 6
            elif line.startswith("##HEAD##"):
                text = line[8:]
                page.insert_text((MARGIN_X, y), text, fontname=FONT, fontsize=12, color=(0, 0, 0.6))
                y += LINE_H + 4
            elif line == "":
                y += LINE_H // 2
            else:
                # Wrap long lines
                while len(line) > 95:
                    page.insert_text((MARGIN_X, y), line[:95], fontname=FONT, fontsize=FONTSIZE)
                    y += LINE_H
                    line = "    " + line[95:]
                page.insert_text((MARGIN_X, y), line, fontname=FONT, fontsize=FONTSIZE)
                y += LINE_H
            if y > 800:
                break
    path = os.path.join(DOCS_DIR, filename)
    doc.save(path)
    doc.close()
    size = os.path.getsize(path)
    print(f"  Created: {filename}  ({size:,} bytes)")


# ─────────────────────────────────────────────────────────────────────────────
# 1. POLÍTICA DE DEVOLUCIONES
# ─────────────────────────────────────────────────────────────────────────────
politica_pages = [[
    "##TITLE##POLÍTICA DE DEVOLUCIONES - TECHHOME",
    "",
    "##HEAD##PLAZOS Y CONDICIONES",
    "Las devoluciones se aceptan en los primeros 30 días desde la fecha de compra.",
    "Motivos de devolución aceptados:",
    "  - Producto dañado: llegó roto, llegó golpeado, tiene golpes o defectos visibles.",
    "  - No funciona: el electrodoméstico está averiado, defectuoso o no arranca.",
    "  - No es lo esperado: no corresponde al pedido, no es lo que pedí.",
    "  - Cambio de opinión: ya no lo necesito, me arrepentí de la compra.",
    "  - Error en pedido: pedido incorrecto, me enviaron otro modelo.",
    "",
    "##HEAD##PROCESO DE DEVOLUCIÓN",
    "1. Contacta con soporte: llama al 900 123 456 o escribe a soporte@techhome.es.",
    "2. Indica el motivo de la devolución y el número de pedido.",
    "3. Conserva el ticket o factura de compra como justificante.",
    "4. El electrodoméstico debe estar en su embalaje original si es posible.",
    "5. TechHome organizará la recogida del producto sin coste adicional para el cliente.",
    "6. Una vez recogido el producto, el reembolso se realiza en 5-10 días hábiles.",
    "",
    "##HEAD##REEMBOLSO",
    "Se reembolsa el precio íntegro del producto.",
    "Los gastos de envío solo se reembolsan si el error fue de TechHome.",
    "El reembolso se realiza en la misma forma de pago utilizada en la compra.",
    "",
    "##HEAD##DEVOLUCIÓN POR AVERÍA O DEFECTO",
    "Si el producto no funciona, está averiado o defectuoso, la devolución puede",
    "tramitarse también como reclamación de garantía.",
    "La garantía TechHome cubre 2 años en piezas y mano de obra desde la compra.",
    "Para gestionar la garantía necesitas el número de serie del electrodoméstico.",
    "El número de serie está en la etiqueta trasera o en la documentación del producto.",
    "",
    "##HEAD##GARANTÍA Y NÚMEROS DE SERIE",
    "Cada electrodoméstico TechHome tiene un número de serie único.",
    "Formato según tipo de producto:",
    "  - Lavadoras serie LF: LF-XXXXXX-YYYY (etiqueta panel trasero)",
    "  - Frigoríficos serie NF: NF-XXXXXX-YYYY (etiqueta panel trasero)",
    "  - Lavavajillas serie LV: LV-XXXXXX-YYYY (etiqueta interior puerta)",
    "El número de serie es necesario para cualquier reclamación de garantía.",
    "Ejemplo: LF-483921-2024, NF-219847-2024, LV-102345-2024",
    "",
    "Contacto servicio postventa: 900 123 456 | soporte@techhome.es",
    "Horario: Lunes a Viernes 9:00-18:00.",
]]

# ─────────────────────────────────────────────────────────────────────────────
# 2. MANUAL LAVAVAJILLAS
# ─────────────────────────────────────────────────────────────────────────────
lavavajillas_pages = [
    # Página 1 - Especificaciones
    [
        "##TITLE##MANUAL DE USUARIO - LAVAVAJILLAS TECHHOME",
        "Modelos: LV-12S, LV-14S, LV-14I",
        "",
        "##HEAD##ESPECIFICACIONES TÉCNICAS",
        "LV-12S (estrecho, 45 cm):",
        "  Capacidad: 12 cubiertos | Ancho: 45 cm | Consumo agua: 9.5 L/ciclo",
        "  Nivel sonoro: 49 dB | Clase energética: A++ | Peso: 42 kg",
        "  Programas: Intensivo 70C, Normal 50C, Eco 45C, Rapido 45C",
        "",
        "LV-14S (ancho, 60 cm):",
        "  Capacidad: 14 cubiertos | Ancho: 60 cm | Consumo agua: 10.5 L/ciclo",
        "  Nivel sonoro: 47 dB | Clase energética: A+++ | Peso: 52 kg",
        "  Programas: Intensivo 70C, Normal 50C, Eco 45C, Rapido 45C, Delicados 40C",
        "",
        "LV-14I (integrable, 60 cm):",
        "  Capacidad: 14 cubiertos | Ancho: 60 cm | Consumo agua: 10.0 L/ciclo",
        "  Nivel sonoro: 45 dB | Clase energética: A+++ | Peso: 50 kg",
        "  Programas: Intensivo 70C, Normal 50C, Eco 45C, Rapido 45C, Delicados 40C",
        "",
        "##HEAD##INSTALACIÓN Y CONEXIÓN",
        "Presión de agua: 0.5-10 bar. Temperatura de entrada: máx 60°C.",
        "Tensión: 220-240 V / 50 Hz. Potencia: 2100 W.",
        "Número de serie: LV-XXXXXX-YYYY en etiqueta interior de la puerta.",
    ],
    # Página 2 - Programas y mantenimiento
    [
        "##TITLE##LAVAVAJILLAS TECHHOME - PROGRAMAS Y MANTENIMIENTO",
        "",
        "##HEAD##PROGRAMAS DISPONIBLES",
        "Intensivo 70°C: para cazos, sartenes y vajilla muy sucia. Ciclo: 135 min.",
        "Normal 50°C: uso diario estándar, vajilla moderadamente sucia. Ciclo: 90 min.",
        "Eco 45°C: maxima eficiencia energética y de agua, ciclo largo. Ciclo: 195 min.",
        "Rapido 45°C: vajilla poco sucia o recién usada. Ciclo: 30 min.",
        "Delicados 40°C: cristal, porcelana fina y plásticos sensibles. Ciclo: 75 min.",
        "",
        "##HEAD##LIMPIEZA DEL FILTRO (realizar mensualmente)",
        "1. Retire la rejilla del suelo del lavavajillas girándola.",
        "2. Gire el filtro cilíndrico 90° en sentido antihorario y extráigalo.",
        "3. Enjuague el filtro bajo agua corriente fría con un cepillo suave.",
        "4. Limpie también la malla plana en la base del depósito.",
        "5. Reinstale el filtro girándolo hasta encajar correctamente.",
        "AVISO: No utilice el lavavajillas sin el filtro instalado.",
        "Si el lavavajillas no desagua, el primer paso es limpiar el filtro.",
        "",
        "##HEAD##DESCALCIFICACIÓN Y SAL REGENERANTE",
        "Añada sal regenerante en el depósito de sal (tapa roscada en el suelo).",
        "Frecuencia: cada 4-6 semanas según la dureza del agua local.",
        "El indicador luminoso de sal se encenderá cuando el nivel sea bajo.",
        "Ajuste el nivel de dureza: posición 1 (agua blanda) a 5 (agua muy dura).",
        "Agua dura (>21°dH): posición 4-5. Agua media (10-21°dH): posición 3.",
        "",
        "##HEAD##BRILLO Y ABRILLANTADOR",
        "Rellene el dispensador de abrillantador cuando el indicador se encienda.",
        "El abrillantador evita las manchas de cal y mejora el secado.",
        "Ajuste el nivel (1-6) si quedan gotas o manchas blancas en la vajilla.",
    ],
    # Página 3 - Códigos de error
    [
        "##TITLE##LAVAVAJILLAS TECHHOME - CÓDIGOS DE ERROR SERIE LV",
        "",
        "##HEAD##TABLA DE CÓDIGOS DE ERROR",
        "AL1 - Sin suministro de agua",
        "  Causa: grifo de agua cerrado, filtro de entrada obstruido.",
        "  Solucion: abrir grifo, limpiar filtro de entrada (ref: FIL-LV12).",
        "",
        "AL2 - Error de desague / lavavajillas no desagua",
        "  Causa: filtro interior obstruido, manguera de desague doblada o bloqueada.",
        "  Solucion: limpiar filtro interior (ver seccion Limpieza del Filtro), revisar manguera.",
        "",
        "AL3 - Temperatura excesiva / fallo termostato",
        "  Causa: fallo en el termostato o en la resistencia de calentamiento.",
        "  Solucion: apagar equipo, esperar 30 min y llamar al servicio tecnico 900 123 456.",
        "",
        "AL4 - Puerta abierta durante el ciclo",
        "  Causa: puerta no cerrada correctamente o sensor de puerta defectuoso.",
        "  Solucion: abrir y cerrar la puerta firmemente hasta escuchar el clic de enclavamiento.",
        "",
        "AL5 - Deposito de sal vacio",
        "  Causa: sin sal regenerante en el deposito de descalcificacion.",
        "  Solucion: rellenar sal regenerante (ver seccion Descalcificacion).",
        "",
        "AL6 - Fallo en el calentador / resistencia",
        "  Causa: resistencia de calentamiento defectuosa.",
        "  Solucion: contactar servicio tecnico TechHome: 900 123 456.",
        "",
        "AL7 - Error sensor de turbidez",
        "  Causa: sensor de turbidez sucio o defectuoso.",
        "  Solucion: limpiar el sensor en la base del deposito; si persiste, llamar a tecnico.",
        "",
        "AL8 - Sobrepresion de agua (presion de red superior a 10 bar)",
        "  Causa: presion de la red de agua muy alta.",
        "  Solucion: instalar un reductor de presion en la entrada de agua.",
        "",
        "AL9 - Error en el tablero electronico / placa de control",
        "  Causa: fallo en la placa de control electronico.",
        "  Solucion: desconectar el equipo 10 minutos; si persiste, contactar tecnico.",
        "",
        "AL10 - Fugas de agua detectadas",
        "  Causa: junta de puerta danada, nivel de agua excesivo o conexion suelta.",
        "  Solucion: revisar junta de puerta; si hay agua visible llamar a tecnico urgente.",
        "",
        "AL11 - Error de comunicacion interna",
        "  Causa: fallo en bus de datos interno entre modulos.",
        "  Solucion: reiniciar equipo; si persiste, contactar servicio tecnico.",
        "",
        "AL12 - Error de conectividad WiFi/NFC (modelos smart)",
        "  Causa: fallo en modulo de conectividad inalambrica.",
        "  Solucion: restablecer configuracion WiFi desde la app TechHome.",
        "",
        "GARANTIA LAVAVAJILLAS: 2 anos piezas y mano de obra.",
        "Numero de serie: etiqueta en el interior de la puerta. Formato: LV-XXXXXX-YYYY",
        "Contacto: 900 123 456 | soporte@techhome.es",
    ],
]

# ─────────────────────────────────────────────────────────────────────────────
# 3. COMPARATIVA DE MODELOS
# ─────────────────────────────────────────────────────────────────────────────
comparativa_pages = [
    # Página 1 - Lavadoras
    [
        "##TITLE##COMPARATIVA DE MODELOS - LAVADORAS TECHHOME",
        "",
        "##HEAD##TH-LF900X (gama alta)",
        "  Capacidad: 9 kg | Centrifugado: 1400 rpm | Dimensiones: 600x850x600 mm",
        "  Peso: 73 kg | Nivel sonoro: 49 dB lavado / 74 dB centrifugado",
        "  Programas: Algodon Intensivo, Eco 40-60, Delicados, Antialergico, Rapido",
        "  Clase energetica: A+++ | Consumo: 52 kWh/ano | Agua: 48 L/ciclo",
        "  Funciones especiales: AutoDose, Steam (vapor), Wi-Fi, pantalla LCD",
        "  Numero serie ejemplo: LF-483921-2024",
        "",
        "##HEAD##TH-LF750X (gama media-alta)",
        "  Capacidad: 7 kg | Centrifugado: 1200 rpm | Dimensiones: 600x845x550 mm",
        "  Peso: 68 kg | Nivel sonoro: 52 dB lavado / 77 dB centrifugado",
        "  Programas: Algodon, Eco 40-60, Delicados, Rapido 30",
        "  Clase energetica: A++ | Consumo: 60 kWh/ano | Agua: 52 L/ciclo",
        "  Funciones especiales: AutoDose, pantalla LED",
        "  Numero serie ejemplo: LF-156732-2023",
        "",
        "##HEAD##TH-LF1100X (gama premium)",
        "  Capacidad: 11 kg | Centrifugado: 1600 rpm | Dimensiones: 600x850x650 mm",
        "  Peso: 82 kg | Nivel sonoro: 47 dB lavado / 72 dB centrifugado",
        "  Programas: Algodon Intensivo, Eco 40-60, Delicados, Antialergico, Rapido, Lana",
        "  Clase energetica: A+++ | Consumo: 45 kWh/ano | Agua: 44 L/ciclo",
        "  Funciones especiales: AutoDose, Steam, Wi-Fi, Autodispensador",
        "",
        "##HEAD##DIFERENCIAS CLAVE: TH-LF900X vs TH-LF750X",
        "  + TH-LF900X: 2 kg mas de capacidad (9 vs 7 kg), mejor para familias grandes.",
        "  + TH-LF900X: centrifugado 200 rpm mas potente (1400 vs 1200 rpm).",
        "  + TH-LF900X: mas silenciosa en centrifugado (74 vs 77 dB).",
        "  + TH-LF900X: clase A+++ frente a A++, consume menos (52 vs 60 kWh/ano).",
        "  + TH-LF900X: incluye funcion Steam (vapor) para higienizar ropa.",
        "  + TH-LF750X: precio mas competitivo, ideal para hogares de 2-3 personas.",
        "  + TH-LF750X: mas estrecha en profundidad (550 vs 600 mm).",
        "",
        "##HEAD##DIFERENCIAS CLAVE: TH-LF1100X vs TH-LF900X",
        "  + TH-LF1100X: 2 kg mas de capacidad (11 vs 9 kg), ideal para familias numerosas.",
        "  + TH-LF1100X: mas silenciosa (47 vs 49 dB en lavado).",
        "  + TH-LF1100X: menor consumo energetico (45 vs 52 kWh/ano).",
        "  + TH-LF1100X: incluye programa Lana y Autodispensador avanzado.",
    ],
    # Página 2 - Frigoríficos
    [
        "##TITLE##COMPARATIVA DE MODELOS - FRIGORÍFICOS TECHHOME",
        "",
        "##HEAD##TH-NF550C (gama alta, combi No Frost)",
        "  Capacidad total: 550 L (390L frigorifico + 160L congelador)",
        "  Dimensiones: 700x1850x700 mm | Peso: 95 kg | Nivel sonoro: 39 dB",
        "  Clase energetica: A++ | Tecnologia: No Frost total (frigorifico + congelador)",
        "  Funciones: SuperFrio, Modo Vacaciones (+15°C), Control digital tactil",
        "  Temperatura frigorifico: 2-8°C | Temperatura congelador: -18/-24°C",
        "  Numero de serie: NF-219847-2024 (formato NF-XXXXXX-YYYY)",
        "",
        "##HEAD##NF-450C (gama media, combi)",
        "  Capacidad total: 450 L (310L frigorifico + 140L congelador)",
        "  Dimensiones: 680x1820x660 mm | Peso: 80 kg | Nivel sonoro: 41 dB",
        "  Clase energetica: A+ | Tecnologia: No Frost solo en congelador",
        "  Funciones: SuperFrio, Control mecanico de temperatura",
        "  Temperatura frigorifico: 2-8°C | Temperatura congelador: -18°C",
        "",
        "##HEAD##NF-700C (gama premium, americano side-by-side)",
        "  Capacidad total: 700 L (420L frigorifico + 280L congelador)",
        "  Dimensiones: 910x1780x720 mm | Peso: 130 kg | Nivel sonoro: 42 dB",
        "  Clase energetica: A+++ | Tecnologia: No Frost total + compresor Inverter",
        "  Funciones: SuperFrio, Modo Vacaciones, Wi-Fi, Dispensador agua/hielo",
        "  Temperatura frigorifico: 1-7°C | Temperatura congelador: -16/-24°C",
        "",
        "##HEAD##DIFERENCIAS CLAVE: TH-NF550C vs NF-450C",
        "  + TH-NF550C: 100 L mas de capacidad total (550 vs 450 L).",
        "  + TH-NF550C: No Frost TOTAL (frigorifico y congelador) vs solo congelador en NF-450C.",
        "  + TH-NF550C: mas silencioso (39 vs 41 dB).",
        "  + TH-NF550C: clase A++ frente a A+, mas eficiente energeticamente.",
        "  + TH-NF550C: control digital vs control mecanico del NF-450C.",
        "  + NF-450C: precio mas asequible, adecuado para cocinas de tamano medio.",
        "",
        "##HEAD##DIFERENCIAS CLAVE: NF-700C vs TH-NF550C",
        "  + NF-700C: 150 L mas de capacidad (700 vs 550 L), formato americano.",
        "  + NF-700C: clase A+++ vs A++, el mas eficiente de la gama.",
        "  + NF-700C: incluye dispensador de agua fria y hielo integrado.",
        "  + NF-700C: compresor Inverter para mayor durabilidad y silencio.",
        "  + TH-NF550C: diseno combi clasico, encaja mejor en cocinas europeas.",
        "",
        "##HEAD##NÚMEROS DE SERIE Y GARANTÍA",
        "Lavadoras: formato LF-XXXXXX-YYYY en etiqueta panel trasero.",
        "Frigoríficos: formato NF-XXXXXX-YYYY en etiqueta panel trasero.",
        "Lavavajillas: formato LV-XXXXXX-YYYY en etiqueta interior puerta.",
        "Garantía estándar: 2 años piezas + mano de obra para todos los productos.",
        "Garantía especial: 5 años en compresor para frigoríficos serie NF.",
        "Para activar garantía proporcionar número de serie al 900 123 456.",
    ],
]

# ─────────────────────────────────────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    print(f"Creando PDFs en: {DOCS_DIR}")
    make_pdf("politica_devoluciones.pdf", politica_pages)
    make_pdf("manual_lavavajillas_ejemplo.pdf", lavavajillas_pages)
    make_pdf("comparativa_modelos.pdf", comparativa_pages)
    print("\nTodos los PDFs creados correctamente.")
    print("Archivos en documentos/:")
    for f in sorted(os.listdir(DOCS_DIR)):
        size = os.path.getsize(os.path.join(DOCS_DIR, f))
        print(f"  {f}  ({size:,} bytes)")
