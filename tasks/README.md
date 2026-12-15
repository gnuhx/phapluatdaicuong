# Danh sách task

Tên file: `<Status>_Component_Feature_<TaskID>_<TaskDetail>.md`

Status: `Todo`, `InProgress`, `Blocked` (chờ người dùng), `Review` (xong code, chờ chạy thật), `Done`.
Đổi trạng thái thì đổi cả tên file.

| ID | Status | Task |
|---|---|---|
| S0-01 | Done | [Khởi tạo repo & cấu trúc thư mục](Done_Infra_RepoSetup_S0-01_KhoiTaoRepoVaCauTruc.md) |
| S0-02 | Blocked | [OpenAI: API key + chặn chi tiêu $5](Blocked_Llm_OpenAiBudget_S0-02_ApiKeyVaGioiHanChiTieu.md) |
| S0-03 | Blocked | [MongoDB Atlas cluster (AWS Singapore)](Blocked_Database_MongoAtlas_S0-03_TaoClusterSingapore.md) |
| S0-04 | Done | [Config + LLM factory](Done_Llm_ConfigFactory_S0-04_SettingsVaLlmFactory.md) |
| S0-05 | Blocked | [AWS account: IAM, region, cảnh báo chi phí](Blocked_Infra_AwsAccount_S0-05_IamRegionCanhBaoChiPhi.md) |
| S0-06 | Done | [Bộ tài liệu demo + test_queries](Done_Data_DemoCorpus_S0-06_TaiLieuDemoVaTestQueries.md) |
| S1-01 | Done | [Loader PyMuPDF + chất lượng chữ + OCR](Done_Ingestion_Loader_S1-01_PyMuPdfChatLuongChuVaOcr.md) |
| S1-02 | Done | [Nhận diện loại văn bản + chunker phân cấp](Done_Ingestion_Chunker_S1-02_NhanDienVaChunkerPhanCap.md) |
| S1-03 | Done | [Làm sạch theo loại văn bản](Done_Ingestion_Cleaner_S1-03_MucLucChuThichPhuLucSuaDoi.md) |
| S1-04 | Done | [Chunk bảng phụ lục](Done_Ingestion_TableChunk_S1-04_ChunkBangPhuLuc.md) |
| S1-05 | Done | [Embed theo batch](Done_Ingestion_Embedding_S1-05_EmbedTheoBatchOpenAi.md) |
| S1-06 | Done | [Lưu MongoDB + Vector Search index](Done_Database_VectorStore_S1-06_LuuMongoVaVectorIndex.md) |
| S1-07 | Done | [Ingest incremental](Done_Ingestion_Incremental_S1-07_HashVaManifest.md) |
| S1-08 | Done | [Sinh câu gợi ý lúc ingest](Done_Ingestion_Suggestions_S1-08_SinhCauGoiY.md) |
| S1-09 | Done | [Human-in-the-loop: 3 điểm duyệt](Done_Ingestion_HumanReview_S1-09_BaDiemDuyetInterrupt.md) |
| S1-10 | Done | [scripts/ingest.py --preview + unit test](Done_Scripts_IngestCli_S1-10_PreviewVaUnitTest.md) |
| X-01 | Done | [Chạy toàn bộ bằng Docker Compose](Done_Infra_DockerCompose_X-01_ChayToanBoBangDockerCompose.md) |
| S2-01 | Review | [MongoVectorRepository ($vectorSearch + filter)](Review_Retrieval_VectorRepository_S2-01_VectorSearchVaFilter.md) |
| S2-02 | Review | [DocumentService: 4 hàm lõi](Review_Tools_DocumentService_S2-02_BonHamLoi.md) |
| S2-03 | Review | [Bọc tool LangChain + docstring](Review_Tools_LangchainTools_S2-03_BocToolVaDocstring.md) |
| S2-04 | Review | [Agent ReAct trên LangGraph (Researcher)](Review_Agents_ReactAgent_S2-04_ResearcherLangGraph.md) |
| S2-05 | Review | [Structured output (3 phần) + Verify trích dẫn](Review_Agents_StructuredAnswer_S2-05_TraLoiBaPhanVaVerify.md) |
| S2-06 | Review | [Event stream: Thought / Action / Observation](Review_Agents_EventStream_S2-06_ThoughtActionObservation.md) |
| S2-07 | InProgress | [Chạy bộ test_queries A–E](InProgress_Eval_TestQueries_S2-07_ChayBoTestQueriesAE.md) |
| S3-01 | Review | [Streamlit: khung app + sidebar + toggle](Review_App_StreamlitShell_S3-01_KhungAppSidebarToggle.md) |
| S3-02 | Review | [Streamlit: chat + st.status hiện từng bước agent](Review_App_ChatStatus_S3-02_ChatVaStatusTungBuoc.md) |
| S3-03 | Review | [Streamlit: câu trả lời 3 phần + căn cứ + nút câu gợi ý](Review_App_AnswerView_S3-03_TraLoiBaPhanCanCuGoiY.md) |
| S3-04 | Review | [Streamlit: cây mục lục + câu gợi ý theo từng văn bản](Review_App_TocSuggestions_S3-04_CayMucLucVaGoiY.md) |
| S3-05 | InProgress | [Streamlit: trang Upload + Chunk inspector](InProgress_App_UploadInspector_S3-05_TrangUploadVaChunkInspector.md) |
| S3-06 | Review | [Lưu hội thoại vào MongoDB + lịch sử chat ở sidebar](Review_App_Conversations_S3-06_LuuHoiThoaiVaLichSu.md) |
| S4-01 | Review | [Bonus A – Fusion RAG (multi-query + RRF)](Review_Retrieval_FusionRag_S4-01_MultiQueryVaRrf.md) |
| S4-02 | InProgress | [Bonus B – MCP server cho bộ tool](InProgress_Mcp_McpServer_S4-02_FastMcpChoBoTool.md) |
| S4-03 | Review | [Bonus C – Multi-agent: Researcher → Writer → Verify](Review_Agents_MultiAgent_S4-03_ResearcherWriterVerify.md) |
| S4-04 | Todo | [(Tuỳ chọn) So sánh 2 cấu hình model trên cùng bộ test](Todo_Eval_ModelCompare_S4-04_SoSanhHaiCauHinhModel.md) |
| S5-01 | Review | [Docker hoá: Streamlit app + MCP server + docker-compose](Review_Infra_DockerProd_S5-01_StreamlitMcpCaddyCompose.md) |
| S5-02 | Blocked | [Deploy lên EC2 (Streamlit + MCP server)](Blocked_Infra_Ec2Deploy_S5-02_DeployLenEc2.md) |
| S5-03 | Blocked | [Secrets, S3 lưu file gốc, CloudWatch log](Blocked_Infra_SecretsS3Logs_S5-03_SsmS3CloudWatch.md) |
| S5-04 | InProgress | [Kịch bản demo 7 bước + video dự phòng](InProgress_Demo_DemoScript_S5-04_KichBan7BuocVaVideo.md) |
| S5-05 | Review | [Ôn vấn đáp + tài liệu kiến trúc](Review_Docs_VanDap_S5-05_OnVanDapVaKienTruc.md) |
| S5-06 | Review | [CI/CD: push lên main → test → tự deploy EC2](Review_Infra_CiCd_S5-06_GithubActionsAutoDeploy.md) |
| S8-01 | Review | [VietMap: tách key bản đồ và key tra cứu](Review_Config_VietMapKeys_S8-01_TachKeyBanDoVaKeyTraCuu.md) |
| S8-02 | Review | [Trích phân khu, tuyến đường, trọng tâm, giai đoạn](Review_Ingestion_PlanExtract_S8-02_TrichPhanKhuTuyenDuongTrongTam.md) |
| S8-03 | Review | [Tra địa danh qua VietMap + nạp GeoJSON số hoá](Review_Maps_Geocode_S8-03_TraDiaDanhVaNapGeoJson.md) |
| S8-04 | Blocked | [Tab Bản đồ cạnh heatmap](Blocked_App_MapTab_S8-04_TabBanDoCanhHeatmap.md) |
