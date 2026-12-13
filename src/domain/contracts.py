"""Answer contract: what the model must return, and what the user finally sees."""

from __future__ import annotations

from pydantic import BaseModel, Field

DISCLAIMER = ("Thông tin chỉ mang tính tham khảo, tổng hợp từ các tài liệu trong kho; "
              "không thay thế tư vấn của luật sư.")
WEB_NOTICE = ("Văn bản trên mạng có thể đã hết hiệu lực hoặc đã bị sửa đổi: cần đối chiếu bản "
              "chính thức (vd trên vbpl.vn) trước khi dùng.")


class Statement(BaseModel):
    noi_dung: str = Field(description="Một ý mà tài liệu nói, viết lại ngắn gọn bằng tiếng Việt")
    can_cu: list[str] = Field(description="id của các đoạn làm căn cứ cho ý này, chép đúng "
                                          "trường `id` trong kết quả tool")


class WebStatement(BaseModel):
    noi_dung: str = Field(description="Một ý lấy từ trang web, viết lại ngắn gọn bằng tiếng Việt")
    url: str = Field(description="`url` của trang, chép đúng từ kết quả web_search")
    trich: str = Field(description="Câu trích NGUYÊN VĂN từ `noi_dung` của trang đó (ít nhất "
                                   "vài chữ), chứng minh cho ý này")


class WebCitation(WebStatement):
    """A web statement that passed verify, with what code (not the model) knows about it."""

    tieu_de: str = ""
    ten_mien: str = ""
    chinh_thuc: bool = False
    ngay_truy_cap: str = ""  # ISO date the page was fetched


class AnswerDraft(BaseModel):
    """Structured output requested from the model. Every field is required (strict schema);
    empty lists are fine."""

    tom_tat: str = Field(description="Trả lời thẳng câu hỏi trong 1-3 câu")
    theo_van_ban: list[Statement] = Field(description="Những gì tài liệu nói, mỗi ý có căn cứ")
    nhan_dinh: list[str] = Field(description="Suy luận, so sánh, phân tích của AI (không phải "
                                             "nguyên văn tài liệu). Để trống với câu tra cứu")
    can_them_nguon: list[str] = Field(description="Những gì câu hỏi cần mà tài liệu trong kho "
                                                  "không nói tới. Để trống nếu đủ")
    van_ban_thieu: list[str] = Field(
        default_factory=list,
        description="Tên văn bản (và Điều nếu biết) nghi là chứa phần còn thiếu nhưng chưa có "
                    "trong kho, vd 'Bộ luật Dân sự 2015, Điều 586'. Chỉ ghi sau khi đã tìm "
                    "bằng thuật ngữ pháp lý mà vẫn không thấy. Để trống nếu đủ")
    tu_web: list[WebStatement] = Field(
        default_factory=list,
        description="Ý lấy từ kết quả web_search (nguồn ngoài kho), mỗi ý một url và câu trích "
                    "nguyên văn. KHÔNG đưa các ý này vào theo_van_ban. Để trống nếu không tra web")
    cau_hoi_goi_y: list[str] = Field(description="2-3 câu hỏi tiếp theo người dùng có thể hỏi")


class Finding(BaseModel):
    noi_dung: str = Field(description="Một phát hiện từ tài liệu, đủ ý và số liệu")
    can_cu: list[str] = Field(description="id của các đoạn làm căn cứ, chép đúng trường `id` "
                                          "trong kết quả tool")


class ResearchNotes(BaseModel):
    """Handoff from Researcher to Writer: the only thing the Writer sees."""

    findings: list[Finding] = Field(description="Những gì tài liệu nói, mỗi ý có căn cứ")
    gaps: list[str] = Field(description="Những gì câu hỏi cần mà tài liệu trong kho không có")
    van_ban_thieu: list[str] = Field(
        default_factory=list,
        description="Tên văn bản (và Điều nếu biết) nghi là chứa phần còn thiếu, chưa có trong kho")
    web_findings: list[WebStatement] = Field(
        default_factory=list,
        description="Ý lấy từ kết quả web_search, mỗi ý một url và câu trích nguyên văn. Để trống "
                    "nếu không tra web")


class Citation(BaseModel):
    id: str
    van_ban: str | None = None
    ten: str | None = None
    vi_tri: str = ""
    trich: str = ""


class LegalAnswer(AnswerDraft):
    """Draft after verification: citations resolved from the database, warnings attached."""

    tu_web: list[WebCitation] = Field(default_factory=list)  # verified, see citations.check_web
    can_cu: list[Citation] = Field(default_factory=list)
    canh_bao: list[str] = Field(default_factory=list)
    mien_tru: str = DISCLAIMER


def to_markdown(answer: LegalAnswer) -> str:
    """Plain Markdown rendering, shared by the terminal and the Streamlit chat."""
    index = {c.id: i for i, c in enumerate(answer.can_cu, 1)}
    out = [answer.tom_tat]
    if answer.theo_van_ban:
        out.append("\n**📘 Theo tài liệu trong kho**")
        for s in answer.theo_van_ban:
            refs = "".join(f"[{index[i]}]" for i in s.can_cu if i in index)
            out.append(f"- {s.noi_dung} {refs}".rstrip())
    if answer.nhan_dinh:
        out.append("\n**Nhận định của AI** (không phải nội dung văn bản)")
        out += [f"- {x}" for x in answer.nhan_dinh]
    if answer.can_them_nguon or answer.van_ban_thieu:
        out.append("\n**Cần thêm nguồn**")
        out += [f"- {x}" for x in answer.can_them_nguon]
        if answer.van_ban_thieu:
            out.append("- Văn bản nghi là còn thiếu trong kho: " + "; ".join(answer.van_ban_thieu))
    if answer.tu_web:
        out.append("\n**🌐 Từ nguồn ngoài (chưa kiểm duyệt)**")
        for w in answer.tu_web:
            tag = "nguồn nhà nước" if w.chinh_thuc else "tham khảo"
            out.append(f"- {w.noi_dung} («{w.trich}», {w.ten_mien or w.url}, {tag}): {w.url}")
        out.append(f"_{WEB_NOTICE}_")
    if answer.can_cu:
        out.append("\n**Căn cứ**")
        out += [f"[{index[c.id]}] {c.van_ban} · {c.vi_tri}" for c in answer.can_cu]
    if answer.canh_bao:
        out.append("\n" + "\n".join(f"⚠️ {w}" for w in answer.canh_bao))
    out.append(f"\n_{answer.mien_tru}_")
    return "\n".join(out)
