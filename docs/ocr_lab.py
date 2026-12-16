"""Benchmark aislado en data/ocr_lab. No consulta enlaces."""
import os
import json
from pathlib import Path
import re
from statistics import median
import subprocess
import sys
from time import perf_counter

os.environ["OMP_THREAD_LIMIT"] = "2"
os.chdir(Path(__file__).resolve().parents[1] / "data" / "ocr_lab")
out = Path("resultados")
out.mkdir(exist_ok=True)
pattern = re.compile(r"https?://(?:chat\.whatsapp\.com/[A-Za-z0-9]+|wa\.me/[0-9]+)", re.I)


def generate():
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
    import qrcode
    fonts = Path(os.environ["WINDIR"]) / "Fonts"
    urls = ["https://chat.whatsapp.com/" + code for code in
            ("DemoABC123xyZ789Prueba", "TestO0Il1VvAaBbCc12345", "FalsoMotosQ7gK4wX98Jn2")]
    urls += ["https://wa.me/120255501" + n for n in ("01", "38", "94")]
    cases = []
    for style in ("limpio", "comprimido", "inclinado", "pequeno", "borroso"):
        for i in range(7):
            url = urls[i] if i < 6 else "https://example.org/demo"
            qr_url = urls[(i+3)%6] if i < 6 else "https://example.org/demo"
            im = Image.new("RGB", (1200, 660), "white")
            draw = ImageDraw.Draw(im)
            draw.rectangle((0,0,1200,125), fill="#153050")
            draw.text((40,32),"FERIA LOCAL  /  CANCÚN",font=ImageFont.truetype(str(fonts/"arialbd.ttf"),44),fill="white")
            font = ImageFont.truetype(str(fonts/["arial.ttf","calibri.ttf","consola.ttf"][i%3]),34)
            assert draw.textlength(url,font=font) < 1150
            for y,line in [(165,"Información y registro"),(235,url),(420,"Consulta el programa")]:
                draw.text((40,y),line,font=font,fill="#192838")
            qr = qrcode.QRCode(box_size=3 if style=="pequeno" else 7,border=4)
            qr.add_data(qr_url)
            im.paste(qr.make_image().convert("RGB"),(840,315))
            if style=="inclinado":
                im=im.rotate(5,resample=Image.Resampling.BICUBIC,fillcolor="white")
            if style=="borroso":
                im=im.filter(ImageFilter.GaussianBlur(1.8))
            if style in ("comprimido","pequeno"):
                im=im.resize((600,330) if style=="comprimido" else (480,264),Image.Resampling.LANCZOS)
            file=out/f"{style}_{i}.jpg"
            im.save(file,quality=32 if style=="comprimido" else 93)
            cases.append(dict(file=str(file),style=style,ocr=url if i<6 else "",qr=qr_url if i<6 else ""))
    (out/"casos.json").write_text(json.dumps(cases,indent=2))


def run(engine):
    import psutil
    start=perf_counter()
    from PIL import Image
    if engine=="tesseract":
        import tesserocr
        api=tesserocr.PyTessBaseAPI(path=".",lang="spa",psm=tesserocr.PSM.SPARSE_TEXT)
        def read(im):
            api.SetImage(im)
            return api.GetUTF8Text()
    elif engine=="rapidocr":
        from rapidocr_onnxruntime import RapidOCR
        import numpy as np
        api=RapidOCR(intra_op_num_threads=2,inter_op_num_threads=1)
        def read(im):
            rows,_=api(np.array(im)[:,:,::-1].copy(),use_cls=False)
            return "\n".join(r[1] for r in rows or [])
    elif engine=="opencv":
        import cv2
        import numpy as np
        cv2.setNumThreads(2)
        api=cv2.QRCodeDetector()
        def read(im):
            return api.detectAndDecode(np.array(im.convert("L")))[0]
    elif engine in ("zxing", "zxing_retry"):
        import zxingcpp
        def read(im):
            result=zxingcpp.read_barcode(im,formats=zxingcpp.BarcodeFormat.QRCode)
            if not result and engine=="zxing_retry" and im.width<800:
                big=im.resize((im.width*3, im.height*3),Image.Resampling.BICUBIC)
                result=zxingcpp.read_barcode(big,formats=zxingcpp.BarcodeFormat.QRCode)
            return result.text if result else ""
    else:
        raise ValueError(engine)
    init=perf_counter()-start
    kind="qr" if engine in ("opencv","zxing","zxing_retry") else "ocr"
    results=[]
    for case in json.loads((out/"casos.json").read_text()):
        im=Image.open(case["file"]).convert("RGB")
        start=perf_counter()
        raw=read(im)
        ms=1000*(perf_counter()-start)
        links=pattern.findall(raw)
        expected=case[kind]
        results.append(dict(file=case["file"],style=case["style"],expected=expected,
                            exact=expected in links if expected else not links,ms=round(ms,2),
                            links=links,raw=raw))
    mem=psutil.Process().memory_info().peak_wset/1024**2
    positive=[r for r in results if r["expected"]]
    summary=dict(engine=engine,kind=kind,exact=sum(r["exact"] for r in positive),
                 wrong=sum(bool(r["links"]) and not r["exact"] for r in positive),
                 negatives=sum(r["exact"] for r in results if not r["expected"]),
                 init_s=round(init,2),first_ms=results[0]["ms"],
                 median_ms=round(median(r["ms"] for r in results[1:]),1),
                 total_s=round(sum(r["ms"] for r in results)/1000,2),peak_mb=round(mem,1))
    print(summary,flush=True)
    (out/f"{engine}.json").write_text(json.dumps(dict(summary=summary,results=results),indent=2))


def report():
    engines = ("zxing", "zxing_retry", "opencv", "tesseract", "rapidocr")
    lines = [
        "# Prueba local de OCR y QR",
        "",
        "Se midieron 35 carteles sintéticos. Cada uno de los seis pares de enlaces se repitió en cinco condiciones. Los otros cinco carteles usaron example.org como control negativo. El QR y el texto de cada cartel contienen URL distintas.",
        "",
        "| Motor | Exactos /30 | Grupos /15 | wa.me /15 | URL erróneas | Controles correctos /5 | Mediana ms | Pico MiB | Total s |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    details = ["", "## Aciertos por condición (de 6)", "",
               "| Motor | Limpio | Comprimido | Inclinado | Pequeño | Borroso |",
               "|---|---:|---:|---:|---:|---:|"]
    for name in engines:
        data = json.loads((out/f"{name}.json").read_text())
        s = data["summary"]
        cases = [r for r in data["results"] if r["expected"]]
        groups = sum(r["exact"] for r in cases if "chat." in r["expected"])
        values = [name,s["exact"],groups,s["exact"]-groups,s["wrong"],s["negatives"],
                  s["median_ms"],s["peak_mb"],s["total_s"]]
        lines.append("| " + " | ".join(map(str,values)) + " |")
        counts = [sum(r["exact"] for r in cases if r["style"] == key)
                  for key in ("limpio","comprimido","inclinado","pequeno","borroso")]
        details.append("| " + " | ".join(map(str,[name,*counts])) + " |")
    lines += details + ["", "## Cómo interpretar las mediciones", "",
        "Se exige la URL exacta, incluidas mayúsculas y minúsculas. Las URL erróneas incluyen enlaces truncados. El resto de fallos son lecturas sin URL reconocible. Los controles evalúan falsos positivos del extractor de WhatsApp.",
        "",
        "Cada motor se ejecuta en un proceso independiente. La mediana excluye la primera lectura. El total suma las 35 lecturas, sin la inicialización ni la apertura de archivos. La memoria es el máximo del conjunto de trabajo del proceso en Windows.",
        "",
        "ZXing con reintento (zxing_retry) amplía tres veces las imágenes de menos de 800 píxeles de ancho si falla la lectura inicial. RapidOCR usa PP-OCRv4 con ONNX en CPU y sin clasificador de orientación. Tesseract usa español y texto disperso. Se comparan estas configuraciones concretas.",
        "",
        "La muestra utiliza Arial, Calibri y Consolas. No permite estimar la precisión en publicaciones reales. Ningún enlace se visita. Los JSON incluyen el texto reconocido y los resultados por cartel."]
    (out/"informe.md").write_text("\n".join(lines)+"\n",encoding="utf-8")


if __name__=="__main__":
    if sys.argv[1:]==["report"]:
        report()
        sys.exit()
    if len(sys.argv)>1:
        run(sys.argv[1])
    else:
        generate()
        for name in ("zxing","zxing_retry","opencv","tesseract","rapidocr"):
            subprocess.run([sys.executable,str(Path(__file__).resolve()),name],check=True)
        report()
