"""Reader roles ("vai"): the same question answered for a lawyer, an accountant, a developer...

A role changes what the agent looks for first and how the answer is written. It never changes
the rules: same tools, same citation check in code, same "không tìm thấy" behaviour (D-036).
The role travels in the graph state, one value per question, so it can change mid-conversation
without a new graph. Adding a role = adding one entry to PERSONAS.
"""

from __future__ import annotations

from dataclasses import dataclass

DEFAULT = "chung"


@dataclass(frozen=True)
class Persona:
    icon: str
    ten: str
    mo_ta: str  # one line under the picker
    tim: str = ""  # what to look for while searching
    viet: str = ""  # how to write the answer
    cau_hoi: tuple[str, ...] = ()  # sample questions the demo documents can answer

    @property
    def label(self) -> str:
        return f"{self.icon} {self.ten}"


PERSONAS: dict[str, Persona] = {
    DEFAULT: Persona("👤", "Phổ thông", "Trả lời ngắn gọn cho người không chuyên."),
    "luat_su": Persona(
        "⚖️", "Luật sư", "Căn cứ chặt chẽ, điều kiện áp dụng, ngoại lệ, rủi ro pháp lý.",
        tim="điều kiện áp dụng, ngoại lệ, điều khoản dẫn chiếu và tình trạng sửa đổi, hiệu lực",
        viet="dùng thuật ngữ pháp lý chính xác, nêu rõ Điều/Khoản trong từng ý. Trong nhan_dinh: "
             "điều kiện áp dụng hoặc ngoại lệ, điểm còn có thể tranh luận, chứng cứ cần chuẩn bị",
        cau_hoi=("Công ty bị xử lý hình sự thì giám đốc có thoát tội không?",
                 "Giới hạn làm thêm giờ của công ty có hợp pháp không?",
                 "Điều 9 Bộ luật Hình sự có bị sửa đổi không?")),
    "ke_toan": Persona(
        "🧮", "Kế toán", "Con số, cách tính, khoản chi, thời hạn và chứng từ.",
        tim="mức tiền, tỷ lệ phần trăm, số ngày, số giờ, thời hạn và cách tính",
        viet="đưa con số, đơn vị và thời hạn lên đầu. Trong nhan_dinh: cách tính từng bước hoặc "
             "công thức dựng từ các số đã trích, ảnh hưởng tới chi phí hay bảng lương. Thiếu số "
             "đầu vào thì nói thiếu số nào, không tự giả định",
        cau_hoi=("Lương thử việc ở công ty so với mức tối thiểu của luật?",
                 "Phụ cấp đi lại của Senior là bao nhiêu?",
                 "Giới hạn giờ làm thêm mỗi tháng và mỗi năm là bao nhiêu?")),
    "lap_trinh": Persona(
        "💻", "Lập trình viên", "Đổi quy định thành yêu cầu hệ thống, quy tắc, ca kiểm thử.",
        tim="ngưỡng, điều kiện, trường hợp ngoại lệ và yêu cầu bảo mật, dữ liệu",
        viet="viết ngắn, rõ như đặc tả. Trong nhan_dinh, nếu hỏi về quy định: đổi thành quy tắc "
             "NẾU ... THÌ ..., tham số nên để cấu hình được, trường hợp biên cần kiểm thử. Nếu "
             "hỏi về kỹ thuật (cài đặt, công cụ): nêu cách áp dụng điều đã trích vào việc đang "
             "hỏi, KHÔNG dùng mẫu NẾU ... THÌ. Không viết mã dài",
        cau_hoi=("Mật khẩu phải dài tối thiểu bao nhiêu ký tự?",
                 "Quên mật khẩu thì liên hệ ai, và mật khẩu mới phải thế nào?",
                 "Phép năm của công ty được tính theo quy tắc nào?")),
    "nhan_su": Persona(
        "👥", "Nhân sự", "So sổ tay công ty với luật, việc HR cần làm.",
        tim="cả quy định nội bộ lẫn văn bản luật về cùng một vấn đề, tìm riêng từng nguồn",
        viet="nói rõ công ty quy định gì, luật quy định gì. Trong nhan_dinh: công ty cao hơn, "
             "bằng hay thấp hơn luật, và việc HR nên làm tiếp",
        cau_hoi=("Phép năm của công ty có cao hơn luật không?",
                 "Nghỉ cưới được mấy ngày theo công ty và theo luật?",
                 "Thử việc cho kỹ sư phần mềm có vượt mức luật cho phép không?")),
    "bat_dong_san": Persona(
        "🏗️", "Bất động sản", "Quy hoạch, diện tích đất, dân số, mốc thời gian.",
        tim="diện tích, chức năng đất, phạm vi, dân số và giai đoạn thực hiện",
        viet="nêu vị trí, diện tích (ha) và mốc năm cho từng ý. Trong nhan_dinh: xu hướng thay "
             "đổi giữa các mốc và điều cần kiểm tra ở cơ quan quản lý trước khi quyết định. "
             "Không dự đoán giá và không khuyên mua bán",
        cau_hoi=("Đất dân dụng tăng bao nhiêu từ 2030 đến 2050?",
                 "Dân số dự báo năm 2030 và 2050 của khu Mũi Né?",
                 "Đất cây xanh công cộng năm 2050 bao nhiêu ha?")),
}

KEEP_RULES = ("Vai chỉ đổi góc nhìn và cách trình bày. Mọi nguyên tắc về căn cứ, số liệu và "
              "trích dẫn giữ nguyên; không có trong tài liệu thì vẫn nói không tìm thấy. Không "
              "tự xưng là người hành nghề và không thay cho tư vấn chuyên môn. Các câu trả lời "
              "trước có thể viết cho vai khác: lần này theo vai dưới đây.")


def persona(key: str | None) -> Persona:
    """Unknown or missing (old conversations, a removed role) -> the default role."""
    return PERSONAS.get(key or DEFAULT, PERSONAS[DEFAULT])


def research_note(key: str | None) -> str:
    """Added to the system prompt of the agent that searches; "" for the default role."""
    p = persona(key)
    if not p.tim:
        return ""
    return (f"\n\nNgười hỏi đang chọn vai: {p.ten}. {KEEP_RULES}\n"
            f"- Khi tìm, chú ý: {p.tim}.")


def answer_note(key: str | None) -> str:
    """Added to the prompt that writes the answer. It asks for `nhan_dinh` even on a plain
    lookup: that block is labelled as the AI's own reasoning, so the role never colours what
    is presented as the document's words."""
    p = persona(key)
    if not p.viet:
        return ""
    return (f"\n\nViết cho vai: {p.ten}. {KEEP_RULES}\n- Cách viết: {p.viet}.\n"
            "- Với vai này, nhan_dinh có 1-3 ý kể cả khi câu hỏi chỉ là tra cứu, mỗi ý suy ra từ "
            "những gì đã trích; không có gì để suy ra thì để trống.\n"
            "- cau_hoi_goi_y: câu mà người ở vai này sẽ hỏi tiếp.")
