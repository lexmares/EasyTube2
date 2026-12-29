from easytube.gui.sizing import fit_size


def test_pantalla_grande_usa_el_tamano_deseado():
    assert fit_size(780, 760, (1920, 1040)) == (780, 760)


def test_laptop_pequena_recorta_al_alto_disponible():
    # 1366×768 con barra de tareas: quedan unos 728 px de alto útil
    assert fit_size(780, 760, (1366, 728)) == (780, 655)  # 90 % de 728
    # Configuración: como máximo 85 % del alto
    assert fit_size(600, 900, (1366, 728), max_h=0.85) == (600, 618)


def test_pantalla_muy_angosta_y_sin_informacion():
    assert fit_size(780, 760, (640, 480)) == (608, 432)
    assert fit_size(780, 760, None) == (780, 760)
