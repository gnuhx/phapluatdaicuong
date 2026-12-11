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
| S1-05 | Review | [Embed theo batch](Review_Ingestion_Embedding_S1-05_EmbedTheoBatchOpenAi.md) |
| S1-06 | Review | [Lưu MongoDB + Vector Search index](Review_Database_VectorStore_S1-06_LuuMongoVaVectorIndex.md) |
| S1-07 | Review | [Ingest incremental](Review_Ingestion_Incremental_S1-07_HashVaManifest.md) |
| S1-08 | Review | [Sinh câu gợi ý lúc ingest](Review_Ingestion_Suggestions_S1-08_SinhCauGoiY.md) |
| S1-09 | Review | [Human-in-the-loop: 3 điểm duyệt](Review_Ingestion_HumanReview_S1-09_BaDiemDuyetInterrupt.md) |
| S1-10 | Done | [scripts/ingest.py --preview + unit test](Done_Scripts_IngestCli_S1-10_PreviewVaUnitTest.md) |
| X-01 | Done | [Chạy toàn bộ bằng Docker Compose](Done_Infra_DockerCompose_X-01_ChayToanBoBangDockerCompose.md) |
