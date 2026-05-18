import json
import csv
import os
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent

def fix_mojibake(text):
    if not isinstance(text, str):
        return text
    try:
        # Intenta revertir el error: UTF-8 interpretado como Latin-1
        # Esto suele arreglar casos como Ã³ -> ó
        return text.encode('latin-1').decode('utf-8')
    except (UnicodeEncodeError, UnicodeDecodeError):
        # Si falla, es que no era ese el problema o tiene caracteres mezclados
        return text

def fix_json_file(filename):
    if not os.path.exists(filename):
        return
    print(f"Corrigiendo {filename}...")
    with open(filename, "r", encoding="utf-8") as f:
        data = json.load(f)
    
    # Mapear correcciones en cada elemento
    fixed_data = []
    for item in data:
        new_item = {}
        for k, v in item.items():
            if k == "body" or k == "title" or k == "description" or k == "author":
                new_item[k] = fix_mojibake(v)
            else:
                new_item[k] = v
        fixed_data.append(new_item)
    
    with open(filename, "w", encoding="utf-8") as f:
        json.dump(fixed_data, f, ensure_ascii=False, indent=4)
    print(f"-> {filename} corregido.")

def fix_csv_file(filename):
    if not os.path.exists(filename):
        return
    print(f"Corrigiendo {filename}...")
    
    rows = []
    # Leemos el CSV (asumiendo que fue guardado con utf-8-sig o utf-8)
    with open(filename, "r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames
        for row in reader:
            new_row = {}
            for k, v in row.items():
                new_row[k] = fix_mojibake(v)
            rows.append(new_row)
            
    with open(filename, "w", encoding="utf-8-sig", newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    print(f"-> {filename} corregido.")

if __name__ == "__main__":
    fix_json_file(BASE_DIR / "news_ocde_data.json")
    fix_csv_file(BASE_DIR / "news_ciper_data.csv")
