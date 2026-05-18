import requests
from bs4 import BeautifulSoup
import json
import csv
import os
import re
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent

def extract_ciper_content():
    """
    Lee las URLs de CIPER, visita cada una y extrae el autor y el cuerpo de la noticia.
    Exporta los resultados a un archivo CSV.
    """
    input_file = BASE_DIR / "urls_ciper_ocde.json"
    output_file = BASE_DIR / "news_ciper_data.csv"
    
    if not os.path.exists(input_file):
        print(f"Error: No se encuentra el archivo {input_file}")
        return

    with open(input_file, "r", encoding="utf-8") as f:
        news_list = json.load(f)

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    }

    scraped_data = []
    total = len(news_list)
    
    print(f"--- Iniciando extracción de contenido para {total} noticias de CIPER ---")

    for i, item in enumerate(news_list, 1):
        url = item['url']
        print(f"[{i}/{total}] Procesando: {url[:60]}...", end="\r")
        
        try:
            response = requests.get(url, headers=headers, timeout=15)
            response.raise_for_status()
            soup = BeautifulSoup(response.text, 'html.parser')

            # 1. Extracción del Autor
            author = "anónimo"
            author_p = soup.find('p', class_='article-big-text__author')
            if author_p:
                # Caso A: Tiene un anchor con clase text-underline
                author_a = author_p.find('a', class_='text-underline')
                if author_a:
                    author = author_a.get_text(strip=True)
                else:
                    # Caso B: Texto directo (limpiando "Por" o "Enviado por")
                    raw_author = author_p.get_text(strip=True)
                    # Limpiamos prefijos comunes
                    author = re.sub(r'^(Por|Enviado por)\s+', '', raw_author, flags=re.IGNORECASE)

            # 2. Extracción del Cuerpo (p.texto-nota)
            paragraphs = soup.find_all('p', class_='texto-nota')
            clean_paragraphs = []
            
            for p in paragraphs:
                # Descartar si contiene alguna imagen
                if p.find('img'):
                    continue
                
                text = p.get_text(strip=True)
                if text:
                    clean_paragraphs.append(text)
            
            full_body = "\n\n".join(clean_paragraphs)

            # Guardamos los datos
            scraped_data.append({
                "titulo": item['title'],
                "url": url,
                "fecha": item.get('date', 'N/A'),
                "autor": author,
                "cuerpo": full_body
            })

        except Exception as e:
            print(f"\nError procesando {url}: {e}")
            continue

    # 3. Exportar a CSV
    keys = ["titulo", "url", "fecha", "autor", "cuerpo"]
    with open(output_file, "w", encoding="utf-8-sig", newline='') as f:
        writer = csv.DictWriter(f, fieldnames=keys)
        writer.writeheader()
        writer.writerows(scraped_data)

    print(f"\n--- Proceso completado ---")
    print(f"Noticias procesadas: {len(scraped_data)}")
    print(f"Resultados guardados en '{output_file}'")

if __name__ == "__main__":
    extract_ciper_content()
