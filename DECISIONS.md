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

## D-021 · Fusion RAG nằm trong `search_documents`, gộp bằng RRF (k = 60)
- **Quyết định:** bật Fusion thì mỗi lần search: LLM viết lại câu hỏi thành 4 câu dùng từ pháp lý (`FUSION_VARIANTS`), embed cả 5 câu trong **một** lần gọi API, tìm song song (`asyncio.gather` + `to_thread`, vì pymongo là sync), gộp bằng Reciprocal Rank Fusion: điểm = Σ 1/(60 + hạng). Kết quả trả về kèm `bien_the` để UI hiện các câu viết lại.
- **Vì sao:** đây là workflow cố định, không phải agent: agent vẫn chỉ thấy 1 tool. RRF chỉ dùng thứ hạng nên không cần chuẩn hoá điểm giữa các câu; đoạn được nhiều câu cùng tìm ra sẽ lên đầu. 60 là hằng số trong bài báo gốc (Cormack và cộng sự, 2009).
- **Đánh đổi:** mỗi lần search tốn thêm 1 lần gọi LLM (vài trăm token) và khoảng 1 giây. Viết lại lỗi thì quay về tìm bằng câu gốc. Câu hỏi có "Điều N" vẫn được tra thẳng như cũ (D-019).
- **Đo thật** ("Bị bắt OT quá nhiều thì sao?"): bật hay tắt đều ra Điều 107 đứng đầu, token gần như bằng nhau. Lý do: agent đã tự viết câu tìm bằng từ pháp lý trước khi gọi tool, nên Fusion có ích nhất khi câu tìm còn là văn nói, hoặc khi tool được gọi thẳng (MCP, script). Khi vấn đáp, nói rõ: đây là bổ trợ cho độ phủ, không phải phép màu.
- **Sửa kèm:** tool `search_documents` trước đây khai báo `k = 5` nên luôn ghi đè top-k người dùng chọn; nay `k` để trống thì lấy theo slider.

## D-022 · MCP server: dùng lại 4 tool LangChain, agent chỉ được đọc
- **Quyết định:** `mcp_server/server.py` (FastMCP, streamable HTTP, cổng 8000) đăng ký 4 tool bằng `to_fastmcp(make_tools(service))` của langchain-mcp-adapters, nên docstring tiếng Việt chỉ có một nguồn. Thêm `ingest_file` (chỉ nhận tên file trong thư mục dữ liệu, bỏ mọi đường dẫn). Phía agent, `MultiServerMCPClient` hỏi server có những tool nào lúc khởi động (`MCP_URL`).
- **Agent chỉ đọc:** client lọc bỏ `ingest_file`, agent trả lời chỉ có 4 tool tra cứu. Tài liệu có thể chứa câu prompt injection; agent không có tool ghi thì không thể bị lừa ghi vào kho.
- **Sync wrapper:** tool MCP chỉ có bản async và trả về content block; graph chạy sync (Streamlit) và verify đọc kết quả tool dạng JSON, nên mỗi tool được bọc lại: chạy trên một event loop nền, nối text block thành chuỗi.
- **Chưa làm hết:** card yêu cầu "chỉ MCP server được đọc/ghi MongoDB". Hiện ở chế độ MCP, tool của agent đi qua MCP, nhưng app vẫn đọc MongoDB cho lịch sử chat, mục lục, inspector và bước verify (kiểm id có trong DB). Muốn tách hẳn thì phải đưa thêm các thao tác đó thành tool MCP: để người dùng quyết.
- **Fusion ở chế độ MCP:** do server quyết định (`FUSION_RAG`), toggle trên UI bị khoá.

## D-023 · Multi-agent: graph là người quản lý, Writer chỉ thấy ResearchNotes
- **Quyết định:** `researcher ⇄ tools → notes → writer → verify`, không có LLM supervisor. Researcher là ReAct có tool; node `notes` tổng hợp thành `ResearchNotes {findings[{noi_dung, can_cu}], gaps[]}`; đây là bàn giao (event `handoff`, UI hiện JSON). Writer không có tool, chỉ nhận câu hỏi + ResearchNotes, không thấy kết quả tool thô. Verify như D-016; sai thì trả Writer viết lại 1 lần.
- **Vì sao:** tách "tìm" và "viết" giúp kiểm được Writer có bịa không (chỉ được dùng id trong notes), và giao diện chia rõ 3 khung. Đổi lại tốn thêm 1 lần gọi LLM so với single agent (notes + writer thay cho answer).
- **Checkpoint riêng theo chế độ:** state hai graph khác nhau, nên chế độ multi dùng `thread_id:multi`; đổi chế độ giữa chừng thì nạp lại lịch sử từ `conversations` (D-020).

## D-024 · Deploy: Caddy + overlay compose, secrets từ SSM vào RAM, file gốc đồng bộ S3
- **Compose 3 lớp:** `compose.yaml` (local: app 8501, MCP 8000 để demo) + `infra/docker-compose.prod.yml` (Caddy HTTPS ở 443, app và MCP không mở cổng, app lấy tool qua `http://mcp:8000/mcp`) + `infra/docker-compose.aws.yml` (log `awslogs` lên CloudWatch, chỉ dùng trên EC2). Bản production chạy thử được ngay trên máy dev (`https://localhost`).
- **Caddy** thay Nginx: tự xin và gia hạn chứng chỉ Let's Encrypt, proxy websocket của Streamlit mà không cần cấu hình thêm. Chưa có tên miền thì dùng `<ip>.sslip.io`.
- **Secrets:** EC2 đọc `/phapluat/*` trong SSM bằng IAM role, ghi vào `/run/phapluat/app.env` (tmpfs, quyền 600) lúc khởi động; compose nhận file qua `ENV_FILE`. Không có khoá nào nằm trên đĩa hay trong image.
- **File gốc:** `data/raw` là thư mục trên máy (thay container không mất), đồng bộ S3 lúc khởi động và mỗi 5 phút bằng systemd timer, bằng AWS CLI trên máy chứ không thêm boto3 vào app.
- **Đánh đổi:** một EC2, không tự mở rộng; file upload trong 5 phút cuối có thể mất nếu máy chết đột ngột. Đủ cho bản demo online; demo chính vẫn chạy local.

## D-025 · CI/CD: GitHub Actions → OIDC → SSM Run Command, deploy bằng `git checkout` trên EC2
- **Quyết định:** `.github/workflows/ci.yml` chạy `ruff` + `pytest` cho mọi pull request và push lên `main`. Push lên `main` mà test qua thì job `deploy` lấy quyền AWS qua OIDC, gửi SSM Run Command cho EC2 chạy `infra/aws/deploy.sh <sha>`: checkout đúng commit đã test, đọc lại secrets từ SSM, `docker compose up -d --build`, chờ container `app` healthy. Không healthy thì checkout lại commit cũ, dựng lại, job đỏ. Cuối job gọi `https://<SITE_URL>/_stcore/health` từ bên ngoài.
- **Vì sao OIDC + SSM thay SSH:** GitHub không giữ khoá nào (không access key, không SSH key), cổng 22 đóng được; role của GitHub chỉ được `ssm:SendCommand` tới đúng một instance và chỉ nhận được từ environment `production` của repo này (environment giới hạn nhánh `main`).
- **Vì sao build trên EC2 thay vì đẩy image lên registry:** không phải quản thêm ECR/GHCR và quyền pull. Đổi lại mỗi lần deploy mất 1–3 phút build trên t3.small; image build trong lúc container cũ vẫn phục vụ, nên chỉ gián đoạn vài giây lúc thay container. Không gọi `systemctl restart` vì unit đó `down` trước rồi mới build (gián đoạn cả lúc build).
- **An toàn:** máy chạy `deploy.sh` của chính commit được deploy (sửa script là có hiệu lực ngay), chỉ nhận sha đã nằm trên `origin/main`, từ chối khi thư mục trên máy có sửa tay. Hai lần deploy không chạy chồng nhau (`concurrency`, không huỷ giữa chừng). Ai push được lên `main` là deploy được: nên bật branch protection bắt buộc check `test`.
- **Đã kiểm:** actionlint và shellcheck sạch; `tests/test_infra.py` chạy `deploy.sh` thật với git, docker/systemctl/aws giả (rollback, sha lạ, sha sai dạng); bộ test chạy được trong container `python:3.12` sạch, không `.env`, không `data/` (115 qua, 14 bỏ qua vì cần file thật). Phần AWS thật chưa chạy được cho tới khi có EC2 và role.
- **Sửa kèm:** `COMPOSE_FILES` trong `/etc/default/phapluat` nay có ngoặc kép; `deploy.sh` đọc file đó theo kiểu systemd thay vì `source`.

## D-026 · Biểu đồ: số liệu bảng đọc lại từ chunk, heatmap tác động tính một lần mỗi phiên bản file
- **Biểu đồ số liệu (không gọi LLM):** `src/domain/legal/land_use.py` đọc lại các chunk bảng (`kind: "table"`) có đúng 2 năm và cột diện tích (Phụ lục 02 QĐ 5400: 2030/2050). Không lưu bản thứ hai của số liệu, nên sửa OCR là biểu đồ tự đúng theo. Nhóm "Khu ..." lấy theo thứ tự dòng, không theo dòng "Nhóm:" của chunk (dòng đó có khi lệch). Số OCR chưa chắc (`so_lieu_can_kiem`) được đánh ⚠ trên biểu đồ và trong bảng. Chỉ sửa lỗi OCR ở chữ "Đất"/"Tổng" (đã thấy thật), không đoán thêm.
- **Ma trận tác động:** `src/application/ingestion/impacts.py`, mỗi Điều hay Phụ lục một lần gọi LLM (structured output), gộp tới 8.000 ký tự. Phần Mở đầu (căn cứ ban hành) bị bỏ qua. Code kiểm những gì không thể tin model: `chunk_id` phải là đoạn đã đưa cho model; tên nhóm phải nằm trong `group_taxonomy` (nhóm lạ vào hàng chờ duyệt); `nguon: van_ban` phải có `trich` thật sự nằm trong đoạn, so sánh sau khi bỏ dấu, khoảng trắng và dấu câu, và dài ít nhất 12 ký tự. Không khớp thì hạ xuống `nhan_dinh` (viền chấm). Cột: văn bản có Chương thì code tự lấy Chương của đoạn, model không chọn. Văn bản không có Chương (quyết định quy hoạch) thì model chọn trong danh sách hạng mục cố định `PLANNING_ITEMS`.
- **Một lần mỗi phiên bản file:** `impact_runs` lưu `sha256` của manifest, file không đổi thì không gọi lại. Nếu có lần gọi lỗi thì không lưu hash, lần sau chạy lại cả file. Chạy bằng `scripts/extract_impacts.py` (có `--estimate`) hoặc nút trên trang Tài liệu (hiện ước tính token trước khi bấm). Không gắn vào graph ingest, để việc tốn tiền luôn do người bấm. Ước tính trên preview: QĐ 5400 khoảng 60k token vào (16 lần gọi), BLHS khoảng 112k token vào (107 lần gọi).
- **Sau mỗi câu trả lời:** `ChatTurn(charts=ChartService.for_answer)` tra `impacts` theo các `chunk_id` trong `can_cu`. Ô có đoạn được trích thì giữ màu và có viền đậm, ô còn lại mờ đi. Chunk bảng được trích thì kèm biểu đồ số liệu. Dữ liệu chart lưu vào message trong `conversations`, nên mở lại lịch sử vẫn thấy. Tra cứu lỗi thì bỏ chart, không mất câu trả lời.
- **Màu:** giữ chuẩn của `docs/design/heatmap-tac-dong.html` (xanh/đỏ/cam). Bộ kiểm palette báo xanh–đỏ không phân biệt được với người mù màu đỏ-lục (ΔE 2,5). Vì vậy ô nào cũng in ↑ ↓ ↕ –, và viền liền/chấm phân biệt nguồn: màu không bao giờ là kênh duy nhất. Hai cột năm dùng xanh dương/cam: đạt CVD ΔE ≥ 26 ở cả hai chế độ. Cam chưa đủ tương phản 3:1 trên nền sáng, nên có thêm "Bảng số liệu". Không đặt màu nền, để `theme="streamlit"` lo (lỗi chói ở dark mode lần trước).
- **Bấm vào ô:** Plotly heatmap không gửi được sự kiện chọn ô về Streamlit (`on_select` chỉ chạy với trace hỗ trợ chọn điểm). Thay bằng ô chọn "Xem căn cứ của một ô" ngay dưới heatmap, các ô được trích trong câu trả lời đứng đầu (★). Ô văn bản mở nguyên văn chunk; ô nhận định hiện khối Nhận định + Cần thêm nguồn.
- **Sửa kèm:** `fold()` chuyển sang `src/domain/text.py`, để `src/application/documents` không phải import từ `src/application/ingestion`. `quality.py` vẫn export lại như cũ.

## D-027 · tiktoken chạy offline: encoding nướng sẵn trong image, ước tính thô khi không có
- **Vấn đề:** tiktoken tải file encoding từ Internet ở lần dùng đầu. Trong container không mạng (hoặc test chạy sau proxy chết), ước tính token ở trang Tài liệu treo hay lỗi, kéo theo cả trang.
- **Quyết định:** (1) Dockerfile đặt `TIKTOKEN_CACHE_DIR=/opt/tiktoken` và tải sẵn `cl100k_base` + `o200k_base` lúc build. (2) Đếm token theo đúng model: embedding dùng `cl100k_base`; chat dùng `tiktoken.encoding_name_for_model(CHAT_MODEL)`, `gpt-5*` ra `o200k_base`, model lạ thì cũng `o200k_base` (`src/infrastructure/llm/tokens.py`). (3) Tầng application không import tiktoken: `estimate()` nhận hàm đếm (`counter`) do app/script truyền vào từ bootstrap. Đếm lỗi hay không có hàm đếm thì dùng ước tính thô `len(text) // 3`, giao diện ghi rõ "ước tính thô". (4) `tests/conftest.py` có fixture autouse thay encoding bằng bộ đếm theo từ: toàn bộ test qua khi chặn mạng (`HTTPS_PROXY=http://127.0.0.1:9`).
- **Đánh đổi:** image nặng thêm khoảng 5 MB. Ước tính thô lệch khoảng ±30% với tiếng Việt, nhưng chỉ để biết cỡ chi phí trước khi bấm, không dùng để tính tiền.

## D-028 · Tách lớp truy cập MongoDB: mỗi nhóm collection một store, IngestWriter là Unit of Work
- **Trước:** một class `MongoVectorRepository` khoảng 30 hàm cho mọi collection, mọi nơi nhận cả class, test giả cả class (`FakeRepo`).
- **Quyết định:** theo kiểu repository bên C#: `src/infrastructure/persistence/mongo/` có `MongoContext` (≈ DbContext: client duy nhất, `connect`, `ensure_indexes`) và các store nhỏ dùng chung context: `MongoChunkStore` (search, get_by_ids, get_section, list_chunks), `MongoDocumentCatalog` (documents + manifest + suggestions), `MongoTaxonomyRepository` (nhóm đối tượng, hàng chờ duyệt, review log), `MongoImpactStore` (impacts + impact_runs), `MongoConversationStore`. Mỗi store có một Protocol nhỏ trong `src/domain/ports.py`; `Stores` gom chúng lại như DbContext. Mỗi hàm mà app/ và scripts/ gọi đều có trong một Protocol.
- **IngestWriter = Unit of Work:** ghi một file gồm nhiều bước trên nhiều collection. `MongoIngestWriter.replace_document` giữ đúng thứ tự D-009: chunk mới → xoá chunk cũ không còn → documents → manifest **sau cùng**. Chết giữa chừng thì manifest vẫn là bản cũ, lần sau nạp lại. Có test riêng ghi lại thứ tự gọi.
- **Đã cân nhắc giữ một class:** ít file hơn, một chỗ để đọc. Không giữ vì: hàm nào cũng phụ thuộc vào cả 30 hàm (ChartService chỉ cần impacts + chunks); fake trong test phải giả tất cả; không thấy được ai ghi vào collection nào. Mongo không có transaction nhiều collection rẻ trên M0, nên UoW ở đây là "thứ tự ghi an toàn", không phải transaction thật.
- **Test:** `FakeRepo` tách thành các fake nhỏ (`FakeChunkStore`, `FakeCatalog`, `FakeTaxonomy`, `FakeImpactStore`, `FakeIngestWriter`) dùng chung một kho dict (`FakeStores`), nên dữ liệu seed một lần là mọi store đều thấy.

## D-029 · Ba tầng domain / application / infrastructure, luật phụ thuộc kiểm bằng import-linter
- **Cây:** `src/domain` (model, port, luật thuần: Điều/Khoản, bảng, kiểm trích dẫn, luật ma trận tác động; chỉ Python chuẩn + pydantic) ← `src/application` (use case: ingest, review graph, agent, DocumentService, chart) ← `src/infrastructure` (MongoDB, OpenAI, pymupdf/OCR, splitter của LangChain, adapter tool LangChain/MCP, Settings). `src/bootstrap.py` là composition root duy nhất trong src/ được tạo class cụ thể.
- **Luật (`[tool.importlinter]` trong pyproject, chạy `lint-imports` trong CI):** bootstrap → application → domain; application không import infrastructure hay bootstrap; infrastructure chỉ import domain; domain cấm pymongo, langchain*, langgraph, openai, pymupdf, cv2, numpy, plotly, streamlit, tiktoken. app/, scripts/, mcp_server/ không import thẳng `src.infrastructure`: mcp_server kiểm bằng import-linter; app/ và scripts/ không phải package nên kiểm bằng `ast` trong `tests/test_imports.py`.
- **Vì sao application được dùng LangGraph/langchain-core:** agent nhiều bước và graph duyệt có `interrupt()` *chính là* use case; viết lại một lớp trừu tượng riêng trên LangGraph chỉ để "sạch" thì tốn công, khó đọc mà không đổi được gì (stack đã chốt). Phần không được phụ thuộc là thứ có I/O: OpenAI, MongoDB, file, OCR. Những thứ đó vào qua port (`Embedder`, các store, `DocumentReader`, `TextSplitter`, `DocumentLookup`) hoặc qua `BaseChatModel` được truyền vào.
- **Vì sao app/, mcp_server/, scripts/ nằm ngoài src/:** đó là các điểm vào (Streamlit, server MCP, CLI), mỗi cái là một composition root riêng: đọc Settings, gọi bootstrap, trình bày kết quả. Để ngoài src/ thì src/ là thư viện thuần, import được mà không kéo Streamlit hay FastMCP, và Docker/CI vẫn chạy chúng như cũ.
- **Sửa kèm để giữ luật:** bộ cắt dự phòng (dùng langchain_text_splitters) sang `infrastructure/documents/fallback_chunker.py`; `_pack` của bộ cắt theo Điều viết lại bằng Python thuần, có test so từng kết quả với `RecursiveCharacterTextSplitter` cũ. Regex số `NUMBER` về `domain/legal/tables.py`. `MissingConfig`, `DocumentError` về `domain/errors.py`. `excerpt`, `strip_breadcrumb` về `domain/text.py`. Kiểm trích dẫn tách đôi: luật thuần ở `domain/citations.py`, đọc lịch sử message (ToolMessage) ở `application/research/verify.py`. Ma trận tác động tách đôi tương tự: luật ở `domain/impacts.py`, lần chạy LLM ở `application/ingestion/impacts.py`. Pipeline nhận `IngestConfig`, `DocumentReader`, `TextSplitter` thay vì Settings + loader.
- **Đánh đổi:** nhiều file và nhiều tham số hơn; app phải đi qua bootstrap (thêm một lớp gọi). Không còn module re-export ở chỗ cũ, nên nhánh cũ nào còn import `src.core`/`src.agents`... sẽ phải sửa import khi merge. Test chưa chia thư mục theo tầng vì các file test import chéo fixture/hằng số của nhau; chia lúc này chỉ đổi đường dẫn mà không thêm giá trị.

## D-030 · Xoá tài liệu: DB trước (chunk đầu, manifest cuối), rồi file; S3 xoá qua danh sách `.deleted`
- **Thứ tự trong Mongo** (`MongoIngestWriter.delete_document`, cùng Unit of Work với lúc ghi, D-028): `chunks` → `impacts` + `impact_runs` → bỏ tên file khỏi `sources` của hàng chờ duyệt (nhóm đã duyệt giữ nguyên) → `documents` → `manifest` **cuối**. Chunk đi đầu vì đó là thứ agent tìm và trích: xoá xong bước một là không ai trích được nữa, dù các bước sau có lỗi. Manifest đi cuối vì nó là dấu "file này đang có trong kho": lỗi giữa chừng thì tài liệu vẫn hiện trong danh sách, admin bấm xoá lần nữa là xong. Bước nào cũng không lỗi khi không còn gì để xoá (idempotent), nên xoá lại an toàn.
- **Đánh đổi của manifest-cuối:** nếu xoá dừng giữa chừng mà người dùng nạp lại đúng file đó, ingest thấy manifest cũ nên bỏ qua. Cách xử lý: xoá lại cho xong rồi mới nạp. Nút xoá vẫn hiện vì tài liệu còn trong `documents` hoặc `manifest`.
- **File:** sau DB mới xoá `data/raw/<file>` và cache OCR của file đó. Cache OCR đặt tên theo hash ảnh trang, không theo tên file, nên phải dựng lại ảnh từng trang để tìm (chỉ tốn vài giây, chỉ khi admin xoá). Tên file luôn bị bỏ phần thư mục, nên không xoá được gì ngoài `data/raw`.
- **S3:** `s3-sync.sh push` không dùng `--delete`. Lý do: máy mới hoặc lần `pull` lỗi mà đĩa trống thì `--delete` sẽ xoá sạch S3. Thay vào đó app ghi tên file đã xoá vào `data/raw/.deleted`. Cả `push` lẫn `pull` đều xoá các object đó trên S3 trước khi sync. Danh sách được `mv` sang `.deleted.work` (nguyên tử, app vẫn ghi tiếp vào file mới), và chỉ bị xoá khi mọi lệnh `aws s3 rm` thành công, nên lỗi mạng thì lần sau làm lại. `pull` lúc khởi động cũng xử lý danh sách, nên máy khởi động lại trước lần push 5 phút thì file cũng không quay về. `tests/test_infra.py` chạy script thật với `aws` giả.
- **Vector index trễ (D-014):** vài giây sau khi xoá, `$vectorSearch` có thể còn trả id cũ. Verify (D-016) đọc lại chunk theo id nên gạch trích dẫn đó ("không có trong cơ sở dữ liệu"); có test riêng. Lịch sử chat cũ trích tài liệu đã xoá hiện "tài liệu đã bị xoá" kèm trích đoạn đã lưu lúc trả lời.
- **Quyền:** không có đăng nhập, nên dùng một mã chung `ADMIN_TOKEN` (`.env`, SSM `/phapluat/ADMIN_TOKEN`), nhập ở sidebar, so bằng `hmac.compare_digest`. Không đặt mã thì không hiện nút. Hộp xác nhận bắt gõ lại tên file. Mã này cũng mở nút "Xoá tất cả lịch sử". Đây là cổng chống bấm nhầm và chống người lạ trên bản demo, không phải phân quyền thật.

## D-031 · Kho thiếu: tìm lại bằng thuật ngữ pháp lý khi điểm yếu, rồi mới nói "kho có thể thiếu"
- **Vấn đề:** câu đời thường ("trẻ 5 tuổi gây tai nạn rồi bỏ trốn") không trùng chữ với luật ("người chưa đủ 14 tuổi", "năng lực trách nhiệm hình sự"), nên `search_documents` trả điểm thấp và agent dễ kết luận sai là "kho không có".
- **Ở tầng tool (`DocumentService.search`):** không trúng Điều cụ thể và cosine cao nhất `< WEAK_SCORE` (mặc định 0,70, nằm giữa mức "liên quan" ≥0,72 và "lạc đề" ~0,63 đo trên Atlas) → tự chạy lại một lượt Fusion (viết lại câu hỏi thành thuật ngữ pháp lý + RRF), ghi `ghi_chu` cho agent thấy. Vẫn yếu → trả thêm `kho_co_the_thieu: true`. Bật sẵn Fusion (D-021) thì lượt đầu đã là Fusion nên không chạy lại. Câu có điểm tốt không tốn thêm lượt gọi LLM nào.
- **Ở tầng prompt:** cấm kết luận "kho không có" trước khi đã tìm theo từng khía cạnh (hình sự / dân sự / hành chính) bằng thuật ngữ pháp lý. Câu trả lời tách phần trả lời được và phần thiếu; tên văn bản nghi là thiếu nằm trong trường có cấu trúc `van_ban_thieu` (AnswerDraft, ResearchNotes) để UI hiện ở khối "Cần thêm nguồn" và Sprint 7 card 2 (web_search) dùng làm đầu vào.
- **Đánh đổi:** câu thật sự lạc đề tốn thêm một lượt rewriter (~1 lần gọi model nhỏ + embed 3-4 biến thể). Ngưỡng 0,70 lấy từ số đo cũ, chưa tinh chỉnh trên bộ câu F.
- **Đo trước/sau (`scripts/run_queries.py`, nhóm D và F):** cần gọi OpenAI + Atlas thật nên để người dùng tự chạy; kết quả sẽ ghi bổ sung vào đây.

## D-032 · Tool `web_search`: Tavily, nguồn nhà nước xếp trước, trang web cắt gọn và lọc câu ra lệnh
- **So sánh** (giá tra cứu 12/2026, kiểm lại trước khi trả tiền):
  | | Tavily Search | Brave Search API | Web search tool của OpenAI |
  |---|---|---|---|
  | Giá | 1.000 credit miễn phí/tháng; 1-2 credit/lần (basic/advanced); trả thêm ~0,008 USD/credit | ~4-5 USD/1.000 lần, 5 USD credit miễn phí/tháng (cần thẻ) | ~10 USD/1.000 lần + token nội dung tìm được tính như input |
  | Nội dung trang | Có (`raw_content`), một lần gọi | Chỉ snippet, phải tự tải và bóc trang | Model tự đọc, trả câu trả lời tổng hợp kèm link |
  | Lọc domain | `include_domains` | Toán tử `site:` trong câu tìm | Có bộ lọc domain nhưng nằm trong lượt gọi model |
  | Tiếng Việt | Tốt với câu hỏi có tên văn bản | Tốt | Tốt |
  | Kiểm soát | Ta thấy nguyên văn trang, tự cắt, tự lọc | Như Tavily nhưng thêm code tải trang | Không thấy trang gốc: không cắt, không lọc injection, không verify được |
- **Chọn Tavily.** Lý do chính là kiểm soát: đề chấm "document-aware", nên nội dung web phải đi qua code của ta (cắt gọn, gắn cờ, lọc câu ra lệnh) trước khi model đọc, và card verify (Sprint 7 card 3) cần nguyên văn để đối chiếu. OpenAI web search không cho điều đó. Brave làm được nhưng phải tự viết thêm phần tải và bóc HTML. Gói miễn phí đủ cho demo và chấm bài. Gọi bằng `httpx` (đã có sẵn theo openai), không thêm SDK.
- **Ưu tiên nguồn nhà nước:** mỗi lần gọi tìm trước trong `WEB_DOMAINS` (mặc định `vbpl.vn, gov.vn, chinhphu.vn, quochoi.vn`; `gov.vn` khớp mọi trang bộ ngành, so theo cả nhãn nên `fakegov.vn` không khớp). Chưa đủ `WEB_MAX_PAGES` trang thì tìm web mở cho phần còn lại (tối đa 2 lần gọi Tavily mỗi tool call). Trang ngoài danh sách vẫn được trả nhưng gắn `nguon_tham_khao: true`, xếp sau. Chưa đo được Tavily xử lý `include_domains: ["gov.vn"]` theo hậu tố hay không; phân loại của ta không phụ thuộc vào điều đó.
- **Giới hạn ngữ cảnh:** tối đa 3 trang × 3.000 ký tự sau khi bóc thẻ, link markdown và dòng trống; cắt ở cuối câu. Một lượt ≈ 3k token. Prompt cho phép tối đa 2 lần `web_search` mỗi câu hỏi.
- **Prompt injection:** lớp 1 là code: dòng nào nói với trợ lý ("bỏ qua mọi hướng dẫn", "ignore previous instructions", "system prompt", "trả lời rằng"...) bị cắt khỏi trang, trang gắn `nghi_chen_lenh: true`, UI hiện ⚠️. Lớp 2 là prompt: quy tắc 3 (kết quả tool là dữ liệu) cộng quy tắc 6 mới. Thông tin web không được vào `theo_van_ban` (căn cứ chỉ nhận id của kho, verify D-016 vẫn giữ nguyên), chỉ vào `can_them_nguon` / `nhan_dinh` kèm URL. Card 3 sẽ làm trích dẫn web có verify. Lọc bằng regex không chặn được mọi câu chèn lệnh; nó chặn mẫu phổ biến và đánh dấu trang đáng ngờ.
- **Tắt khi thiếu khoá:** không có `TAVILY_API_KEY` (`.env` hoặc SSM `/phapluat/TAVILY_API_KEY`) thì `bootstrap.agent_tools` không thêm tool, agent chạy y như trước. Tool thêm ở bootstrap cho cả chế độ MCP lẫn local, vì nó không cần DB.
- **UI:** kết quả `web_search` là event riêng `web` (🌐), liệt kê link kèm nhãn 🏛️ chính thức / 📰 tham khảo, không in nội dung trang. Link chỉ hiện khi là http(s).

## D-033 · Trích dẫn web: khối riêng `tu_web`, verify bằng url + câu trích nguyên văn
- **Thay một phần D-032:** thông tin web không còn nhét vào `can_them_nguon` / `nhan_dinh` mà có trường riêng `tu_web` (AnswerDraft) / `web_findings` (ResearchNotes). Mỗi ý gồm `noi_dung`, `url`, `trich` do model điền. `tieu_de`, `ten_mien`, `chinh_thuc`, `ngay_truy_cap` do code điền lúc verify (model không được tự khai nguồn là "chính thức").
- **Verify (code, không LLM), `domain/citations.check_web`:** `url` phải là trang `web_search` trả về **trong lượt này** (`verify.seen_pages`, cùng cách cắt lượt với `seen_ids` của D-016). `trich` phải nằm trong `noi_dung` của trang đó, so sánh bằng `quote_found` của D-026 (bỏ dấu, hoa thường, khoảng trắng, dấu câu, ít nhất 12 ký tự). `quote_found` chuyển từ `domain/impacts.py` sang `domain/text.py` để hai nơi dùng chung. So với `noi_dung` đã cắt gọn, tức đúng phần model đã đọc, không so với phần trang bị cắt. Sai thì bỏ ý và thêm cảnh báo. Không bắt viết lại như với chunk: một ý web bị bỏ không làm hỏng phần trả lời từ kho, và đỡ một lượt gọi model.
- **Không trộn:** `finalize` không bao giờ chuyển ý web vào `theo_van_ban`. `can_cu` vẫn chỉ là chunk của kho. Miễn trừ "chỉ tài liệu nội bộ" (Sprint 6) vẫn tính theo chunk.
- **UI:** "📘 Theo tài liệu trong kho" (viền liền) tách khỏi "🌐 Từ nguồn ngoài (chưa kiểm duyệt)" (viền xanh nét đứt, qua class `st-key-web_*` của `st.container(key=...)`). Mỗi ý có câu trích, link domain, nhãn 🏛️ nhà nước / 📰 tham khảo, ngày truy cập. Khối luôn kèm nhắc: văn bản trên mạng có thể đã hết hiệu lực, cần đối chiếu. Link chỉ hiện nếu là http(s).
- **Lịch sử:** `tu_web` nằm trong `LegalAnswer.model_dump()` đã lưu ở `conversations`, nên mở lại vẫn thấy khối web. Câu trả lời cũ không có trường này vẫn đọc được (mặc định rỗng).

## D-034 · Nạp văn bản tìm được trên web: chỉ file gốc PDF từ trang nhà nước, rồi đi đủ 3 điểm duyệt
- **Ai, ở đâu:** nút "📥 Nạp văn bản này vào kho" chỉ hiện trong khối 🌐 của câu trả lời, chỉ cho nguồn `chinh_thuc` (đã qua verify D-033), và chỉ khi đã nhập `ADMIN_TOKEN` (cùng cổng với xoá tài liệu, D-030). Bấm thì sang trang Tài liệu. Khung nạp nằm trên các tab vì Streamlit không mở tab bằng code được.
- **Lấy file gì:** `application/documents/web_import.download_original`. Trang đó là PDF thì lấy luôn. Nếu không, tìm link `.pdf` trong HTML (cả `href` lẫn tham số JS kiểu vbpl.vn "Văn bản gốc"), chỉ giữ link thuộc domain nhà nước, thử tối đa 4 link, và kiểm byte đầu `%PDF` (link ghi .pdf mà trả trang lỗi HTML thì bỏ). Chỉ có bản Word thì báo, vì hệ thống chưa đọc .doc/.docx (`SUPPORTED`). Không có file gốc thì báo và hướng dẫn tải tay. Không bao giờ nạp HTML của trang, kể cả trang luật sư.
- **Tải an toàn:** `infrastructure/web/fetcher.HttpFetcher` tự đi theo redirect (tối đa 3), kiểm từng bước phải là http(s) trên domain nhà nước. Lý do: chặn trang chính thức bị lợi dụng để chuyển server sang địa chỉ nội bộ (SSRF, vd metadata EC2 169.254.169.254). Giới hạn 30 MB, đọc theo luồng, quá thì dừng. Tên file làm sạch thành ASCII không thư mục (`safe_filename`). `LocalSourceFiles.save` mở bằng chế độ `x`, nên không bao giờ ghi đè file gốc đã nạp. Trùng tên thì thêm 8 ký tự hash nội dung. Hạn chế: cùng tên nhưng khác thư mục trên web mà cùng nội dung với file cũ thì vẫn ra bản thứ hai. Khi đó điểm duyệt ① cảnh báo trùng số hiệu.
- **Không đi tắt:** file tải về đi vào đúng `start_job` của tab Nạp tài liệu với `preview=False, auto=False`: ① thông tin văn bản → ② trang cần OCR → ③ nhóm đối tượng → embed. Thiếu khoá OpenAI/Mongo thì dừng ở bước cấu hình, không embed.
- **Trùng số hiệu (D-009) báo trước:** điểm duyệt ① giờ tra `catalog.so_hieu_owner`. Số hiệu đã thuộc file khác thì hiện cảnh báo ngay trên form, trước khi embed, thay vì chỉ ghi cảnh báo sau khi nạp. Nạp lại chính file đó thì không cảnh báo.
- **Hỏi lại:** nạp xong (`indexed`) có nút "🔁 Hỏi lại: «câu cũ»", gửi đúng câu hỏi đã sinh ra khối web về trang Chat. Lần này `search_documents` tìm thấy văn bản mới, nên ý đó chuyển sang khối "📘 Theo tài liệu trong kho" có verify chunk.
- **Demo thật (BLDS 2015, "trẻ 5 tuổi gây tai nạn"):** cần khoá Tavily + OpenAI + Atlas và mạng thật nên để người dùng tự chạy. Ghi kết quả (link vbpl.vn dùng được, số chunk, câu trả lời trước/sau) vào đây sau khi chạy.
