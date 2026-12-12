# Nhật ký quyết định

Mỗi mục: quyết định gì, vì sao, đã cân nhắc phương án nào. Đây là tài liệu ôn vấn đáp.

## D-001 · Stack
- **Quyết định:** LangGraph + OpenAI + MongoDB Atlas Vector Search + Streamlit.
- **Vì sao:** một DB cho cả vector, metadata và lịch sử chat; Streamlit có sẵn `st.status` để hiện từng bước agent (đề bắt buộc).
- **Đã cân nhắc:** Chroma (dữ liệu nằm trên đĩa EC2, dễ mất khi thay máy), React (thêm API, SSE, CORS mà đề không chấm UI).

## D-002 · Chunking
- **Quyết định:** văn bản luật cắt theo Điều/Khoản bằng regex; tài liệu khác dùng Markdown header hoặc Recursive 800/150.
- **Vì sao:** mỗi chunk luật là một đơn vị pháp lý trọn vẹn nên trích dẫn chính xác.
- **Đã cân nhắc:** cắt cố định 800 ký tự cho mọi tài liệu (dễ cắt ngang một Điều).

## D-003 · Tổ chức multi-agent
- **Quyết định:** pipeline, graph là người quản lý: Researcher → Writer → Verify.
- **Vì sao:** luồng cố định, chỉ 2 agent, mọi câu trả lời bắt buộc qua Verify.
- **Đã cân nhắc:** LLM supervisor (tốn thêm lần gọi LLM), peer/swarm (khó đoán, dễ lặp vòng).

## D-004 · Đọc PDF: dựng lại chữ từ toạ độ ký tự
- **Quyết định:** dùng PyMuPDF nhưng không dùng `get_text()`; tự chèn dấu cách dựa vào khoảng hở giữa các ký tự (`text_layout.py`).
- **Vì sao:** trên `blhs.pdf`, PyMuPDF cũng nuốt dấu cách sau chữ có dấu ("Bộluật", "sựcó"), không chỉ pypdf. Khoảng hở 2,5pt vẫn còn nên dựng lại được. Cách này cũng nối dòng bị tách từng chữ và tự bỏ watermark nằm nghiêng.
- **Đã cân nhắc:** pdftotext (đọc đúng nhưng thêm phần mềm ngoài, khó lấy bảng).

## D-005 · OCR: Tesseract đóng gói trong `tesserocr`
- **Quyết định:** `tesserocr` + dữ liệu `vie` (tessdata_best), kết quả lưu cache theo hash ảnh.
- **Vì sao:** không cần quyền sudo, chọn được chế độ đọc cho từng ô bảng. 37 trang mất khoảng 4 phút lần đầu, vài giây ở các lần sau.
- **Phát hiện bản scan:** `text_quality` = tỉ lệ chữ có dấu × (1 − tỉ lệ từ không phải âm tiết tiếng Việt), ngưỡng 0,6. Thực tế QĐ 5400 được 0,0; văn bản tốt trên 0,9.

## D-006 · Số trong bảng scan: bỏ phiếu và gắn cờ
- **Quyết định:** so kết quả Tesseract với lớp chữ ẩn có sẵn trong PDF. Khác nhau thì ưu tiên lớp ẩn và ghi vào `so_lieu_can_kiem`, đồng thời ghi chú ngay trong chunk.
- **Vì sao:** OCR hay mất dấu phẩy (2.266,44 thành 226644), sai số liệu mà không báo thì nguy hiểm hơn là không trả lời được.
- **Giới hạn:** còn 47 số bị gắn cờ, vài số trong đó sai thật. Bảng Phụ lục 01 đọc kém nhất (dấu ≥ bị đọc thành số 2). Có thể vẫn còn số sai mà không bị gắn cờ.

## D-007 · Chunk luật: MAX_CHARS = 2000, không overlap
- **Quyết định:** 1 Điều = 1 chunk; dài hơn 2000 ký tự mới tách xuống Khoản → mục 1.1 → Điểm. Mỗi mảnh lặp lại breadcrumb, tên Điều và câu dẫn.
- **Vì sao:** không cần overlap vì ranh giới là ranh giới pháp lý; câu dẫn lặp lại giữ nghĩa ("Các tình tiết sau là giảm nhẹ:"). Điểm ngắn được gộp (a-d) để chunk không vụn.

## D-008 · Chú thích sửa đổi
- **Quyết định:** đọc phụ lục sửa đổi để biết có những số chú thích nào, rồi xoá lần lượt theo thứ tự trong thân bài.
- **Vì sao:** xoá mọi số lẻ bằng regex sẽ xoá nhầm "14 tuổi", "06 tháng". BLHS: 32/34 chú thích tìm thấy; hai số 14 và 28 không có trong file gốc.

## D-009 · Ingest: embed trước, xoá sau
- **Quyết định:** embed xong mới ghi chunk mới, rồi xoá chunk cũ thừa, cuối cùng mới ghi manifest.
- **Vì sao:** OpenAI lỗi giữa chừng thì bản cũ còn nguyên. Manifest lưu thêm tên model, số chiều, `PIPELINE_VERSION` nên đổi model là tự index lại.
- **Trùng số hiệu:** hai file cùng số hiệu (luật và bản tóm tắt) thì file sau có id dạng `{so_hieu}@{file}` để không ghi đè.

## D-010 · Ingest là workflow, không phải agent
- **Quyết định:** graph LangGraph cố định, 3 điểm `interrupt()`; checkpointer `InMemorySaver`.
- **Vì sao:** các bước cố định nên không cần LLM quyết định đường đi. Duyệt xong trong một phiên nên lưu RAM là đủ; khởi động lại app thì duyệt lại từ đầu.

## D-011 · Môi trường
- **Quyết định:** Python 3.12 + uv.
- **Vì sao:** Python 3.11 (pyenv) trên máy dev thiếu `_ctypes`, pandas/Streamlit không chạy được.

## D-012 · Chạy bằng Docker Compose, MongoDB ở xa (Atlas)
- **Quyết định:** `compose.yaml` (gốc repo) gọi `infra/docker-compose.yml`, gồm `app` (Streamlit) và hai job `ingest`, `test` (profile `tools`). Một image cho cả app và ingest, file `vie.traineddata` có sẵn trong image. **Không chạy MongoDB trong Docker:** app kết nối Mongo ở xa bằng `MONGODB_URI` trong `.env`.
- **Vì sao:** stack đã chốt dùng MongoDB Atlas; một database dùng chung cho máy dev và EC2 thì không phải nạp dữ liệu hai lần. (Đã thử `mongodb-atlas-local` trong compose, sau đó bỏ theo yêu cầu.)
- **Khoá:** đọc từ `.env` qua `env_file` lúc chạy, không đưa vào image (`.dockerignore` loại `.env`).
- **Dữ liệu:** `data/`, `.cache/` (cache OCR) và `out/` được mount từ máy host; container chạy bằng UID 1000 nên file tạo ra vẫn thuộc user trên máy.

## D-013 · Chat model: `gpt-5.4-mini` thay `gpt-5-mini`
- **Quyết định:** mặc định `CHAT_MODEL=gpt-5.4-mini`.
- **Vì sao:** ngày 2026-12-12 OpenAI trả 404 "deprecated" cho `gpt-5-mini` (lệnh liệt kê model vẫn còn tên này, nhưng gọi thì lỗi). `gpt-5.4-mini` là bản mini mới nhất, có giá trên trang chính thức: $0,75 / 1 triệu token vào, $4,50 ra. Nạp đủ bộ 6 file tốn khoảng $0,016 tiền chat.
- **Đổi model:** chỉ sửa `CHAT_MODEL` trong `.env`.

## D-014 · Câu gợi ý: chờ index đồng bộ, ngưỡng 0,68
- **Quyết định:** trước khi chấm điểm câu gợi ý, hỏi lại `$vectorSearch` tới khi thấy chunk của văn bản vừa ghi (tối đa 90 giây). Ngưỡng `suggestion_min_score` = 0,68.
- **Vì sao:** Atlas Vector Search cập nhật index sau khi ghi vài giây (eventual consistency). Lần chạy đầu mất hết 54/54 câu vì tìm quá sớm. Điểm đo được: câu liên quan 0,72 đến 0,84, câu không liên quan 0,63; 0,68 nằm giữa hai mức.

## D-015 · Agent: ReAct tự dựng trên LangGraph, trả lời và kiểm tra là hai node riêng
- **Quyết định:** graph `agent ⇄ tools → answer → verify` tự viết (không dùng `create_react_agent`). `agent` chỉ chọn tool; khi hết tool_call, `answer` gọi `with_structured_output(AnswerDraft)` để ra câu trả lời 3 phần; `verify` là code thuần.
- **Vì sao:** tách được bước "suy luận" và bước "viết câu trả lời có cấu trúc", mỗi node là một bước hiện trên UI; dễ giải thích khi vấn đáp. Đổi lại tốn thêm một lần gọi model (khoảng 30-40% token của câu hỏi).
- **Giới hạn vòng lặp:** tối đa 6 vòng gọi tool thì buộc sang bước trả lời (giới hạn mềm, vẫn ra câu trả lời); `recursion_limit = 30` là chốt chặn cứng, vượt thì trả event `error`.

## D-016 · Verify trích dẫn: phải có trong DB **và** đã được tool trả về ở lượt này
- **Quyết định:** card chỉ yêu cầu "tồn tại trong MongoDB"; tôi thêm điều kiện "đã xuất hiện trong kết quả tool của lượt này".
- **Vì sao:** id có quy luật (`100/2015/QH13::D20`) nên model có thể đoán ra một id có thật mà chưa hề đọc; kiểm "có tồn tại" thôi thì không bắt được. Sai thì viết lại 1 lần; vẫn sai thì bỏ trích dẫn, bỏ luôn ý không còn căn cứ, và ghi cảnh báo.

## D-017 · Tool: bỏ qua bộ lọc loại/lĩnh vực khi đã chỉ định văn bản
- **Quyết định:** `search_documents` có `so_hieu` thì không áp `loai_van_ban`, `linh_vuc`; lọc theo loại/lĩnh vực mà rỗng thì tự tìm lại không lọc.
- **Vì sao:** chạy thử B2, model đoán `loai_van_ban="LUẬT"` cho một "BỘ LUẬT" và `linh_vuc="lao động"` cho sổ tay nội bộ → 2 lần tìm rỗng, tốn thêm 2 vòng.

## D-018 · Event stream bằng `graph.stream(stream_mode="updates")`
- **Quyết định:** mỗi update = một node chạy xong = một bước suy luận; chuẩn hoá thành `AgentEvent(type, node, content, data, tokens, ms)`.
- **Vì sao:** đơn giản hơn `astream_events` (không phải lọc hàng trăm event con), đủ để đo thời gian và token từng bước; Streamlit gọi đồng bộ được. Muốn hiện chữ chạy từng token (React, Phase 2) thì chuyển sang `stream_mode="messages"`.

## D-019 · Tìm kiếm: câu hỏi có "Điều N" thì lấy đúng Điều đó trước
- **Quyết định:** `search_documents` thấy "Điều N" trong câu hỏi thì lấy thẳng Điều N của mỗi văn bản luật (có số hiệu) trong phạm vi tìm, gắn `score = 1.0`, `khop_so_dieu = true`, đặt lên đầu rồi mới tới kết quả vector (bỏ trùng, vẫn giới hạn k).
- **Vì sao:** embedding không phân biệt tốt số Điều. Chạy cả bộ, D6 ("Điều 9 có bị sửa không?") không ra Điều 9. Tra theo metadata `path` thì rẻ và chắc chắn. Đổi lại: nếu nhiều văn bản cùng có Điều N, sẽ có vài kết quả thừa, và agent tự chọn theo tên văn bản.

## D-020 · Streamlit: `st.navigation`, checkpointer trong RAM + nạp lại lịch sử từ MongoDB
- **Trang:** dùng `st.navigation` (trang nằm trong `app/views/`) thay thư mục `pages/`, để sidebar chung (lịch sử, văn bản, cài đặt agent) chỉ viết một lần và trang nào cũng có.
- **Nhớ ngữ cảnh khi hỏi nối tiếp:** checkpointer `InMemorySaver` dùng chung cho mọi biến thể graph (đổi top-k không mất ngữ cảnh), key là `thread_id` của cuộc chat. Khi checkpointer không còn nhớ thread (app khởi động lại, mở cuộc chat cũ), `ChatTurn` nạp lại các câu hỏi + phần tóm tắt câu trả lời từ collection `conversations`. Không thêm gói `langgraph-checkpoint-mongodb`: đỡ một dependency và một collection lớn (checkpoint lưu cả kết quả tool).
- **Đánh đổi:** trong cùng một phiên, câu hỏi nối tiếp gửi lại cả kết quả tool của các lượt trước (tốn token hơn); sau khi khởi động lại thì chỉ còn câu hỏi + tóm tắt.
- **Điền sẵn câu hỏi:** `st.chat_input` không điền giá trị từ code được, nên câu gợi ý từ trang Tài liệu hiện trong ô soạn sẵn (`st.text_area` + Gửi/Huỷ) phía trên ô chat. Câu gợi ý trong khung chat thì bấm là gửi luôn, đúng như card yêu cầu.
- **Fusion / Multi-agent:** đã có nút trên sidebar nhưng Sprint 4 mới nối vào; tạm thời luôn chạy Single agent, top-k chạy thật.
