import re, json, sys
DIEU = re.compile(r"^(?:#+\s*)?Điều\s+(\d+)\.\s*(.+)$", re.M)
CHUONG = re.compile(r"^(?:#+\s*)?Chương\s+([IVXLC]+)", re.M)

def chunk_law(text, van_ban):
    chunks = []
    heads = list(DIEU.finditer(text))
    for i, m in enumerate(heads):
        end = heads[i+1].start() if i+1 < len(heads) else len(text)
        body = text[m.end():end].strip()
        chuong = [c.group(1) for c in CHUONG.finditer(text[:m.start()])]
        chunks.append({
            "id": f"{van_ban}::D{m.group(1)}",
            "metadata": {"van_ban": van_ban, "chuong": chuong[-1] if chuong else None,
                         "dieu": int(m.group(1)), "tieu_de": m.group(2).strip()},
            "text": f"Điều {m.group(1)}. {m.group(2).strip()}\n{body}",
        })
    return chunks

if __name__ == "__main__":
    text = open(sys.argv[1], encoding="utf-8").read()
    chunks = chunk_law(text, "45/2019/QH14")
    with open(sys.argv[2], "w", encoding="utf-8") as f:
        for c in chunks: f.write(json.dumps(c, ensure_ascii=False) + "\n")
    print(f"{'id':<22}{'chương':<8}{'ký tự':>6}  tiêu đề")
    for c in chunks:
        m = c["metadata"]; print(f"{c['id']:<22}{m['chuong'] or '-':<8}{len(c['text']):>6}  {m['tieu_de']}")
