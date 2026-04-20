# -*- coding: utf-8 -*-
"""
SCRIPT: Extract Worst Cases Global
======================================
Objetivo: Extraer máximos y mínimos globales de todas las subcarpetas
y generar una tabla resumen con los peores casos.

Autor: Sistema de Análisis de Fuerzas
Fecha: 2026
"""

import os
import pandas as pd
import numpy as np
from pathlib import Path
from collections import defaultdict

# ============================================================
# CONFIGURACIÓN - EDITA AQUÍ LA RUTA
# ============================================================

root_folder = r"PEGAR_AQUI_RUTA"

# ============================================================
# VALIDACIÓN INICIAL
# ============================================================

def validate_config():
    """Valida que la carpeta exista y sea accesible."""
    if not os.path.exists(root_folder):
        print(f"❌ ERROR: La carpeta no existe: {root_folder}")
        return False
    
    if not os.path.isdir(root_folder):
        print(f"❌ ERROR: No es una carpeta: {root_folder}")
        return False
    
    print(f"✓ Carpeta válida: {root_folder}")
    return True


# ============================================================
# FUNCIONES PRINCIPALES
# ============================================================

def get_step_folders(root_path):
    """
    Obtiene todas las subcarpetas (steps) dentro de la carpeta raíz.
    
    Args:
        root_path (str): Ruta a la carpeta principal
    
    Returns:
        list: Lista de tuplas (nombre_carpeta, ruta_completa) ordenadas
    """
    step_folders = []
    
    try:
        for item in os.listdir(root_path):
            item_path = os.path.join(root_path, item)
            if os.path.isdir(item_path):
                step_folders.append((item, item_path))
    except Exception as e:
        print(f"❌ Error al listar carpetas: {e}")
        return []
    
    # Ordenar por nombre
    step_folders.sort(key=lambda x: x[0])
    
    print(f"✓ Encontradas {len(step_folders)} subcarpetas")
    for name, _ in step_folders:
        print(f"  - {name}")
    
    return step_folders


def read_ring_table(table_path):
    """
    Lee la tabla de anillos desde un archivo .txt
    
    Args:
        table_path (str): Ruta al archivo .txt
    
    Returns:
        pd.DataFrame o None si hay error
    """
    try:
        # Leer con separador de tabulación y decimales con coma
        df = pd.read_csv(table_path, sep="\t", decimal=",")
        return df
    except Exception as e:
        print(f"  ⚠ Error leyendo {table_path}: {e}")
        return None


def extract_numeric_columns(df):
    """
    Extrae las columnas numéricas del dataframe
    
    Args:
        df (pd.DataFrame): Dataframe de entrada
    
    Returns:
        dict: {nombre_columna: [valores_numéricos]}
    """
    numeric_data = {}
    
    for col in df.columns:
        try:
            # Intentar convertir a numérico
            numeric_col = pd.to_numeric(df[col], errors='coerce')
            
            # Si hay al menos un valor válido, guardar
            if numeric_col.notna().any():
                numeric_data[col] = numeric_col.dropna().tolist()
        except:
            pass
    
    return numeric_data


def process_step_folder(step_name, step_path):
    """
    Procesa una carpeta de step y extrae máximos/mínimos.
    
    Args:
        step_name (str): Nombre del step (ej: DY_1_4)
        step_path (str): Ruta a la carpeta del step
    
    Returns:
        dict: {componente: {'max': valor, 'min': valor}} o {} si error
    """
    print(f"\n  Procesando: {step_name}")
    
    step_results = {}
    
    # Buscar archivos .txt en la carpeta
    txt_files = [f for f in os.listdir(step_path) if f.endswith('.txt')]
    
    if not txt_files:
        print(f"    ⚠ No hay archivos .txt en {step_path}")
        return step_results
    
    print(f"    Encontrados {len(txt_files)} archivos .txt")
    
    # Procesar cada archivo .txt encontrado
    for txt_file in txt_files:
        file_path = os.path.join(step_path, txt_file)
        print(f"    Leyendo: {txt_file}")
        
        df = read_ring_table(file_path)
        if df is None:
            continue
        
        # Extraer datos numéricos
        numeric_data = extract_numeric_columns(df)
        
        if not numeric_data:
            print(f"      ⚠ No hay datos numéricos en {txt_file}")
            continue
        
        # Calcular max/min para cada columna
        for col_name, values in numeric_data.items():
            if len(values) == 0:
                continue
            
            max_val = max(values)
            min_val = min(values)
            
            if col_name not in step_results:
                step_results[col_name] = {'max': max_val, 'min': min_val}
            else:
                # Si ya existe, mantener el máximo/mínimo
                step_results[col_name]['max'] = max(step_results[col_name]['max'], max_val)
                step_results[col_name]['min'] = min(step_results[col_name]['min'], min_val)
        
        print(f"      ✓ {len(numeric_data)} columnas procesadas")
    
    return step_results


def find_global_extrema(all_step_data):
    """
    Encuentra los máximos y mínimos globales entre todos los steps.
    
    Args:
        all_step_data (dict): {step_name: {componente: {'max': v, 'min': v}}}
    
    Returns:
        dict: {componente: {'max_val': v, 'max_step': s, 'min_val': v, 'min_step': s}}
    """
    global_extrema = {}
    
    # Recorrer todos los componentes
    all_components = set()
    for step_data in all_step_data.values():
        all_components.update(step_data.keys())
    
    for component in all_components:
        global_extrema[component] = {
            'max_val': -np.inf,
            'max_step': '',
            'min_val': np.inf,
            'min_step': ''
        }
        
        # Buscar máximos y mínimos globales
        for step_name, step_data in all_step_data.items():
            if component in step_data:
                max_val = step_data[component]['max']
                min_val = step_data[component]['min']
                
                if max_val > global_extrema[component]['max_val']:
                    global_extrema[component]['max_val'] = max_val
                    global_extrema[component]['max_step'] = step_name
                
                if min_val < global_extrema[component]['min_val']:
                    global_extrema[component]['min_val'] = min_val
                    global_extrema[component]['min_step'] = step_name
    
    return global_extrema


def create_summary_table(global_extrema, output_path):
    """
    Crea la tabla resumen con máximos y mínimos globales.
    
    Args:
        global_extrema (dict): Datos de extrema globales
        output_path (str): Ruta para guardar el archivo
    """
    
    # Ordenar componentes para presentación
    components = sorted(global_extrema.keys())
    
    # Crear headers
    headers = []
    for comp in components:
        headers.append(f"{comp}_max_value")
        headers.append(f"{comp}_max_step")
        headers.append(f"{comp}_min_value")
        headers.append(f"{comp}_min_step")
    
    # Crear fila de datos
    values = []
    for comp in components:
        values.append(f"{global_extrema[comp]['max_val']:.6g}")
        values.append(global_extrema[comp]['max_step'])
        values.append(f"{global_extrema[comp]['min_val']:.6g}")
        values.append(global_extrema[comp]['min_step'])
    
    # Crear dataframe
    df_summary = pd.DataFrame([values], columns=headers)
    
    # Guardar a archivo
    try:
        df_summary.to_csv(output_path, sep="\t", index=False, decimal=",", encoding='utf-8')
        print(f"\n✓ Tabla resumen guardada en: {output_path}")
        
        # Mostrar en consola
        print("\n" + "="*80)
        print("TABLA RESUMEN DE WORST CASES GLOBALES")
        print("="*80)
        print(df_summary.to_string())
        print("="*80)
        
    except Exception as e:
        print(f"❌ Error guardando tabla resumen: {e}")


def print_detailed_report(all_step_data, global_extrema):
    """
    Imprime un reporte detallado en consola.
    
    Args:
        all_step_data (dict): Datos de todos los steps
        global_extrema (dict): Extrema globales
    """
    print("\n" + "="*80)
    print("REPORTE DETALLADO")
    print("="*80)
    
    for component in sorted(global_extrema.keys()):
        print(f"\n📊 Componente: {component}")
        print(f"  └─ Máximo global: {global_extrema[component]['max_val']:.6g} "
              f"(Step: {global_extrema[component]['max_step']})")
        print(f"  └─ Mínimo global: {global_extrema[component]['min_val']:.6g} "
              f"(Step: {global_extrema[component]['min_step']})")


# ============================================================
# FUNCIÓN PRINCIPAL
# ============================================================

def main():
    """Función principal que orquesta todo el proceso."""
    
    print("\n" + "="*80)
    print("EXTRACTOR DE WORST CASES GLOBALES")
    print("="*80)
    
    # Validar configuración
    if not validate_config():
        return
    
    print(f"\n📁 Carpeta de trabajo: {root_folder}\n")
    
    # Obtener subcarpetas (steps)
    print("🔍 Buscando subcarpetas...")
    step_folders = get_step_folders(root_folder)
    
    if not step_folders:
        print("❌ No se encontraron subcarpetas")
        return
    
    # Procesar cada step
    print("\n📖 Procesando steps...")
    all_step_data = {}
    
    for step_name, step_path in step_folders:
        step_results = process_step_folder(step_name, step_path)
        if step_results:
            all_step_data[step_name] = step_results
    
    if not all_step_data:
        print("\n❌ No se encontraron datos para procesar")
        return
    
    print(f"\n✓ Procesados {len(all_step_data)} steps con datos")
    
    # Encontrar extrema globales
    print("\n🔎 Calculando extrema globales...")
    global_extrema = find_global_extrema(all_step_data)
    
    # Crear tabla resumen
    print("\n📝 Creando tabla resumen...")
    output_file = os.path.join(root_folder, "Worst_Cases_Summary.txt")
    create_summary_table(global_extrema, output_file)
    
    # Imprimir reporte detallado
    print_detailed_report(all_step_data, global_extrema)
    
    print("\n" + "="*80)
    print("✓ PROCESO COMPLETADO EXITOSAMENTE")
    print("="*80 + "\n")


# ============================================================
# PUNTO DE ENTRADA
# ============================================================

if __name__ == "__main__":
    main()
