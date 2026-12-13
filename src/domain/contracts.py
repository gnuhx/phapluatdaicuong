"""Answer contract: what the model must return, and what the user finally sees."""

from __future__ import annotations

from pydantic import BaseModel, Field

DISCLAIMER = ("Thông tin chỉ mang tính tham khảo, tổng hợp từ các tài liệu trong kho; "
              "không thay thế tư vấn của luật sư.")


class Statement(BaseModel):
    noi_dung: str = Field(description="Một ý mà tài liệu nói, viết lại ngắn gọn bằng tiếng Việt")
    can_cu: list[str] = Field(description="id của các đoạn làm căn cứ cho ý này, chép đúng "
                                          "trường `id` trong kết quả tool")


class AnswerDraft(BaseModel):
    """Structured output requested from the model. Every field is required (strict schema);
    empty lists are fine."""

    tom_tat: str = Field(description="Trả lời thẳng câu hỏi trong 1-3 câu")
    theo_van_ban: list[Statement] = Field(description="Những gì tài liệu nói, mỗi ý có căn cứ")
    nhan_dinh: list[str] = Field(description="Suy luận, so sánh, phân tích của AI (không phải "
                                             "nguyên văn tài liệu). Để trống với câu tra cứu")
    can_them_nguon: list[str] = Field(description="Những gì câu hỏi cần mà tài liệu trong kho "
                                                  "không nói tới. Để trống nếu đủ")
    cau_hoi_goi_y: list[str] = Field(description="2-3 câu hỏi tiếp theo người dùng có thể hỏi")


class Finding(BaseModel):
    noi_dung: str = Field(description="Một phát hiện từ tài liệu, đủ ý và số liệu")
    can_cu: list[str] = Field(description="id của các đoạn làm căn cứ, chép đúng trường `id` "
                                          "trong kết quả tool")


class ResearchNotes(BaseModel):
    """Handoff from Researcher to Writer: the only thing the Writer sees."""

    findings: list[Finding] = Field(description="Những gì tài liệu nói, mỗi ý có căn cứ")
    gaps: list[str] = Field(description="Những gì câu hỏi cần mà tài liệu trong kho không có")


class Citation(BaseModel):
    id: str
    van_ban: str | None = None
    ten: str | None = None
    vi_tri: str = ""
    trich: str = ""


class LegalAnswer(AnswerDraft):
    """Draft after verification: citations resolved from the database, warnings attached."""

    can_cu: list[Citation] = Field(default_factory=list)
    canh_bao: list[str] = Field(default_factory=list)
    mien_tru: str = DISCLAIMER


def to_markdown(answer: LegalAnswer) -> str:
    """Plain Markdown rendering, shared by the terminal and the Streamlit chat."""
    index = {c.id: i for i, c in enumerate(answer.can_cu, 1)}
    out = [answer.tom_tat]
    if answer.theo_van_ban:
        out.append("\n**Theo văn bản**")
        for s in answer.theo_van_ban:
            refs = "".join(f"[{index[i]}]" for i in s.can_cu if i in index)
            out.append(f"- {s.noi_dung} {refs}".rstrip())
    if answer.nhan_dinh:
        out.append("\n**Nhận định của AI** (không phải nội dung văn bản)")
        out += [f"- {x}" for x in answer.nhan_dinh]
    if answer.can_them_nguon:
        out.append("\n**Cần thêm nguồn**")
        out += [f"- {x}" for x in answer.can_them_nguon]
    if answer.can_cu:
        out.append("\n**Căn cứ**")
        out += [f"[{index[c.id]}] {c.van_ban} · {c.vi_tri}" for c in answer.can_cu]
    if answer.canh_bao:
        out.append("\n" + "\n".join(f"⚠️ {w}" for w in answer.canh_bao))
    out.append(f"\n_{answer.mien_tru}_")
    return "\n".join(out)
