"use client";

import React, { useState, useEffect, useRef } from "react";
import { Navbar } from "@/components/Navbar";
import { ScriptEditor } from "@/components/ScriptEditor";
import { SceneMediaGrid } from "@/components/SceneMediaGrid";
import { RenderModal } from "@/components/RenderModal";
import {
  ProjectData,
  SceneData,
  SlideDataSpec,
  VideoStyleMode,
  AutoPilotCampaign,
  ViralCNSourcesResponse,
  ViralCNStoryItem,
  checkApiHealth,
  getProjectPreview,
  updateScene,
  triggerRender,
  subscribeRenderStatus,
  generateProject,
  suggestAutoPilotTopics,
  getAutoPilotCampaigns,
  createAutoPilotCampaign,
  connectWebhookConfig,
  getChineseViralSources,
  adaptExternalStory,
  ApprovalQueueResponse,
  getApprovalQueue,
  saveTelegramConfig,
  executeApprovalAction,
} from "@/lib/api";
import { Zap, Sparkles, RefreshCw, FileText, TrendingUp, Film, Wand2, PenTool, Clapperboard, ShoppingBag, Share2, Camera, Palette, Bot, Flame, Globe, ShieldCheck } from "lucide-react";

const STYLE_MODES: Array<{
  id: VideoStyleMode;
  label: string;
  badge: string;
  desc: string;
  placeholder: string;
  defaultBrand: string;
  presets: string[];
}> = [
  {
    id: "stick_explainer",
    label: "Trạm Sạc Não",
    badge: "TREND 2.6M VIEW • LƯU 38%",
    desc: "Nền vàng ấm #F9B962 + nét vẽ người que mực đen: Câu hỏi gây tò mò góc trên + 3 mẹo hack tập trung cực dễ lưu & chia sẻ",
    placeholder: "Nhập chủ đề hack não / tâm lý / học tập (VD: Tại sao càng lướt điện thoại càng lười? 3 mẹo thoát bẫy Dopamine)...",
    defaultBrand: "TRẠM SẠC NÃO",
    presets: [
      "Tại sao càng lướt điện thoại càng lười? 3 mẹo gõ não thoát bẫy Dopamine rẻ tiền",
      "Làm thế nào để nghiện việc học bằng quy tắc 2 phút và hiệu ứng Zeigarnik?",
      "Tại sao người thông minh thường im lặng trước khi ra quyết định? 3 mẹo tâm lý học",
    ],
  },
  {
    id: "book_insight",
    label: "Tư Duy Sách Hay",
    badge: "BẢNG ĐEN + VÍ DỤ VN",
    desc: "Khung 9:16 viền đen + bảng phấn 16:9 doodle kiểu @tuduysachhay.net: Lấy nguyên lý từ sách kinh điển áp vào ví dụ đời thực Việt Nam (Tèo, lương, thuê trọ) + Tổng kết 4 ô Bento",
    placeholder: "Nhập tên cuốn sách hay + tình huống Việt Nam (VD: Tâm Lý Học Về Tiền — Thằng Hùng lương 30tr trắng tay vs Thằng Tèo lương 12tr có 500tr)...",
    defaultBrand: "TƯ DUY SÁCH HAY",
    presets: [
      "Tâm Lý Học Về Tiền (Morgan Housel): Vì sao thằng Hùng lương 30 triệu vẫn trắng tay còn thằng Tèo lương 12 triệu lại có 500 triệu?",
      "Đàm Phán Kiểu Harvard (Getting to Yes): Cách thằng Tèo giữ nguyên giá phòng trọ 4 triệu thay vì xách vali",
      "Atomic Habits: Chữa bệnh lười buổi tối của dân văn phòng bằng quy tắc 2 phút",
    ],
  },
  {
    id: "dark_authority",
    label: "Dark Authority AI",
    badge: "COMMENT-TO-DM • 60FPS",
    desc: "Bố cục 3 dải đen tuyền kiểu @jaxautomates: Hook xanh trên cùng + Thẻ UI/Doanh thu + Phụ đề vàng kem cột phải + CTA Comment từ khóa",
    placeholder: "Nhập ngách AI/SaaS Affiliate muốn kéo comment (VD: Kết nối Claude + OpenArt MCP làm video AI — Comment 'MCP' nhận hướng dẫn miễn phí)...",
    defaultBrand: "AI AUTOMATES",
    presets: [
      "Ngách kiếm tiền AI ít ai chịu nói: Kết nối Claude + OpenArt MCP tạo video 60FPS tự động (Comment 'MCP' nhận hướng dẫn free)",
      "Không cần làm part-time: Công thức Claude + YouTube Shorts + Phễu Comment-to-DM nhận hoa hồng SaaS 30% trọn đời",
      "Bí quyết kéo 100 bình luận mỗi ngày bằng khung hình phòng tối 15 giây và ManyChat tự động nhắn link",
    ],
  },
  {
    id: "real_cinema",
    label: "Phim Ngắn Quay Thật",
    badge: "100% REAL CAMERA • 60FPS",
    desc: "100% cảnh quay máy quay thật chuẩn màu phim nhựa 35mm Lạnh→Ấm + kịch bản lật kèo sâu sắc kiểu Douyin / Zhihu",
    placeholder: "Nhập ý tưởng có kịch tính / lật kèo HOẶC bấm nút '🔥 Săn Kịch Bản Trung Quốc' để chọn cốt truyện triệu view đã Việt hóa...",
    defaultBrand: "GÓC NHÌN",
    presets: [
      "Người bố keo kiệt nhất con hẻm rút sạch sổ tiết kiệm đưa người lạ trước cổng xưởng — cú lật kèo từ tờ biên nhận 3 năm trước",
      "Hiệu ứng con cua trong giỏ: Vì sao người hay cản bước ước mơ của bạn nhất lại chính là người quen gần nhất?",
      "Quy luật 100 bát cơm công sở: Giúp đồng nghiệp 99 lần là hiển nhiên, từ chối 1 lần bị trách ích kỷ",
    ],
  },
  {
    id: "ghibli_2d",
    label: "Hoạt Hình Ghibli",
    badge: "VẼ TAY MÀU NƯỚC • 9:16",
    desc: "Hoạt hình vẽ tay màu nước Studio Ghibli / Bilibili tràn viền 9:16 + cốt truyện cổ tích người lớn có Twist và Kim Cú",
    placeholder: "Nhập cốt truyện cổ tích người lớn kiểu Bilibili / Ghibli (VD: Tiệm cầm đồ thời gian đổi 1 năm ký ức lấy 3 phút gọi về quá khứ)...",
    defaultBrand: "GHIBLI STUDIO",
    presets: [
      "Tiệm cầm đồ thời gian bên ga tàu sương mù đổi 1 năm ký ức lấy 3 phút gọi về quá khứ — vị khách già gọi cho chính mình năm 22 tuổi",
      "Con chó vàng cụt tai đêm nào cũng bám theo cô gái tăng ca lúc 11 giờ — cú lật kèo dưới chiếc vòng cổ vải đỏ",
      "Người thợ sửa đồng hồ làm dừng thời gian miễn phí: Bi kịch khi chàng họa sĩ xin khóa chặt mãi buổi chiều nắng đẹp nhất",
    ],
  },
  {
    id: "affiliate_haul",
    label: "Review Quay Thật",
    badge: "QUAY THẬT + XIN IN4",
    desc: "Cảnh quay căn hộ đời thực ấm áp + lời kể trải nghiệm tự nhiên như bạn bè chia sẻ + tự gắn phễu Affiliate 'Xin IN4'",
    placeholder: "Dán thẳng link sản phẩm Shopee/Lazada/Web HOẶC nhập trải nghiệm đồ dùng muốn chia sẻ tự nhiên...",
    defaultBrand: "GÓC NHỎ",
    presets: [
      "Góc bàn làm việc nhỏ gọn ấm áp sau khi tối giản lại đồ đạc trong phòng",
      "Ba món đồ gia dụng nhỏ giúp buổi sáng đi làm bớt vội vàng hơn hẳn",
      "Thay chiếc đèn bàn ánh sáng vàng dịu nhẹ và cảm giác đọc sách mỗi tối khác hẳn",
    ],
  },
  {
    id: "pixar_3d",
    label: "Hoạt Hình 3D Pixar",
    badge: "ĐA GIỌNG + CHARACTER DNA",
    desc: "Phim hoạt hình 3D kể chuyện, ngụ ngôn, bài học cuộc sống với nhân vật đồng nhất & đối thoại Nam/Nữ",
    placeholder: "Nhập ý tưởng phim hoạt hình 3D (VD: Chú sóc nhỏ học bài học lãi suất kép từ hạt dẻ mùa đông, hay Hành trình cậu bé Minh cứu khu rừng ánh sáng)...",
    defaultBrand: "TKH ANIMATION",
    presets: [
      "Cậu bé Minh và cô bé Linh lạc vào Cửa Hàng Thời Gian: Bài học đắt giá về sự trì hoãn",
      "Chú kiến vàng chăm chỉ và chú ve sầu thời đại số: Ngụ ngôn tích sản tự do tài chính",
      "Bí mật chiếc đồng hồ cát phát sáng của ông nội trên căn gác cổ",
    ],
  },
  {
    id: "anime_cinematic",
    label: "Anime Điện Ảnh",
    badge: "SHINKAI / SỬ THI",
    desc: "Phong cách Anime/Webtoon điện ảnh hào hùng: lịch sử Việt Nam, giả tưởng, kiếm hiệp, tâm lý",
    placeholder: "Nhập cốt truyện Anime (VD: Đêm trước trận Bạch Đằng Giang 1288 dưới sương mù, hoặc Thiếu niên thức tỉnh sức mạnh cổ ngữ)...",
    defaultBrand: "TKH ANIME",
    presets: [
      "Trận Bạch Đằng Giang 1288: Những cọc gỗ ngầm dưới làn sương trắng và ý chí Đại Việt",
      "Chuyến tàu đêm đi qua bầu trời sao: Cuộc gặp gỡ định mệnh giữa hai người lạ",
      "Người gác đền cuối cùng trên đỉnh núi mây mù thức tỉnh cổ kiếm ngàn năm",
    ],
  },
  {
    id: "doodle_2d",
    label: "2D Doodle Giải Thích",
    badge: "VIRAL TRIỆU VIEW",
    desc: "Hoạt hình 2D vẽ tay trên bảng tối kiểu Kurzgesagt / Dan Koe giải thích tâm lý học, kinh tế, khoa học",
    placeholder: "Nhập chủ đề giải thích kiến thức (VD: Hiệu ứng Dopamine rẻ tiền đang bào mòn não bộ thế nào? Tại sao người giàu mua tài sản còn người nghèo mua tiêu sản?)...",
    defaultBrand: "TKH INSIGHT",
    presets: [
      "Bẫy Dopamine rẻ tiền: Tại sao lướt điện thoại 3 tiếng khiến não bạn kiệt sức?",
      "Quy tắc 1% mỗi ngày: Sức mạnh khủng khiếp của thói quen tích lũy nhỏ",
      "Hiệu ứng Dunning-Kruger: Vì sao người biết ít thường tự tin nhất?",
    ],
  },
  {
    id: "docu_cinema",
    label: "Tài Liệu & Bí Ẩn",
    badge: "IMAX 35MM",
    desc: "Phim tài liệu điều tra, bí ẩn lịch sử, thương trường kịch tính với màu phim 35mm & nhạc căng",
    placeholder: "Nhập đề tài tài liệu / bí ẩn / thương trường (VD: Sự sụp đổ chấn động của đế chế Nokia, Bí ẩn tam giác quỷ Bermuda)...",
    defaultBrand: "TKH DOCS",
    presets: [
      "Sự sụp đổ của đế chế Nokia: Một quyết định sai lầm đánh mất cả ngai vàng công nghệ",
      "Bí ẩn thư viện Alexandria cổ đại: Kho tàng tri thức nhân loại biến mất trong biển lửa",
      "Cuộc khủng hoảng hoa Tulip Hà Lan 1637: Bong bóng đầu cơ điên rồ nhất lịch sử",
    ],
  },
  {
    id: "fintech",
    label: "Phân Tích Chứng Khoán",
    badge: "OHLCV + BÁO CHÍ",
    desc: "Đồ họa tài chính chuẩn HMK / TKH Capital: tự kéo nến VNDirect thật, tin báo chí, biểu đồ & 3D",
    placeholder: "Nhập mã cổ phiếu / chủ đề (VD: FPT, VIX, VN-Index tuần này) HOẶC dán nguyên bài phân tích của anh...",
    defaultBrand: "TKH CAPITAL",
    presets: [
      "Thị trường chứng khoán VN-Index lúc này là cơ hội gom hàng hay chuẩn bị có biến?",
      "Cổ phiếu FPT: Định giá hiện tại đã chiết khấu đủ sâu để tích sản chưa?",
      "Nhóm Ngân hàng (MBB, TCB, ACB): Bộ đệm dự phòng nợ xấu và câu chuyện định giá P/B",
    ],
  },
];

export default function DashboardPage() {
  const [apiStatus, setApiStatus] = useState<"checking" | "connected" | "disconnected">("checking");
  const [projectId, setProjectId] = useState<string>("latest");
  const [loading, setLoading] = useState<boolean>(true);

  // Project state
  const [projectData, setProjectData] = useState<ProjectData | null>(null);
  const [seoTitle, setSeoTitle] = useState("");
  const [seoDescription, setSeoDescription] = useState("");
  const [hashtags, setHashtags] = useState<string[]>([]);
  const [scenes, setScenes] = useState<SceneData[]>([]);

  // Scene update states
  const [updatingSceneId, setUpdatingSceneId] = useState<string | null>(null);
  const [regeneratingImageId, setRegeneratingImageId] = useState<string | null>(null);

  // Render & Modal states
  const [isRenderModalOpen, setIsRenderModalOpen] = useState(false);
  const [renderProgress, setRenderProgress] = useState(0);
  const [renderStatus, setRenderStatus] = useState<"IDLE" | "RENDERING" | "COMPLETED" | "FAILED">("IDLE");
  const [renderedVideoUrl, setRenderedVideoUrl] = useState<string | undefined>(undefined);
  const [renderError, setRenderError] = useState<string | undefined>(undefined);

  // 1-Click Multi-Genre AI Video & Animation Studio Inputs
  const [selectedStyle, setSelectedStyle] = useState<VideoStyleMode>("real_cinema");
  const [newTopic, setNewTopic] = useState("");
  const [depthMode, setDepthMode] = useState<"deep" | "quick">("quick");
  const [brandName, setBrandName] = useState("CHỮA LÀNH");
  const [newRatio, setNewRatio] = useState<"9:16" | "16:9" | "1:1">("9:16");
  const [affiliateUrl, setAffiliateUrl] = useState("");
  const [storefrontUrl, setStorefrontUrl] = useState("");
  const [autoPubPlatforms, setAutoPubPlatforms] = useState<string[]>(["webhook"]);
  const [storyBlueprint, setStoryBlueprint] = useState<string>("auto");
  const [isGenerating, setIsGenerating] = useState(false);

  // Chinese Million-View Viral Content Hunter (Douyin / Zhihu / Bilibili / Xiaohongshu)
  const [showCNHunter, setShowCNHunter] = useState(false);
  const [cnTab, setCnTab] = useState<"vault" | "live" | "adapt">("vault");
  const [cnData, setCnData] = useState<ViralCNSourcesResponse | null>(null);
  const [loadingCN, setLoadingCN] = useState(false);
  const [adaptInput, setAdaptInput] = useState("");
  const [isAdapting, setIsAdapting] = useState(false);

  // Pha 3: Telegram 10-Second Approval Gate & Pha 1: ImageProviderRouter Health
  const [showApprovals, setShowApprovals] = useState(false);
  const [approvalData, setApprovalData] = useState<ApprovalQueueResponse | null>(null);
  const [busyApprovalId, setBusyApprovalId] = useState<string | null>(null);
  const [tgBotToken, setTgBotToken] = useState("");
  const [tgChatId, setTgChatId] = useState("");
  const [showTgConfig, setShowTgConfig] = useState(false);

  const refreshApprovalQueue = async () => {
    const q = await getApprovalQueue();
    if (q) setApprovalData(q);
  };

  useEffect(() => {
    refreshApprovalQueue();
  }, [projectData?.status]);

  useEffect(() => {
    if (!showApprovals) return;
    refreshApprovalQueue();
    const timer = setInterval(refreshApprovalQueue, 5000);
    return () => clearInterval(timer);
  }, [showApprovals]);

  const handleSaveTelegram = async () => {
    if (!tgBotToken.trim() || !tgChatId.trim()) return;
    try {
      await saveTelegramConfig(tgBotToken.trim(), tgChatId.trim());
      setShowTgConfig(false);
      setTgBotToken("");
      await refreshApprovalQueue();
    } catch (err: any) {
      alert(err?.message || "Lỗi lưu cấu hình Telegram");
    }
  };

  const handleApprovalAction = async (pid: string, action: "approve" | "rerender" | "reject") => {
    setBusyApprovalId(pid);
    try {
      await executeApprovalAction(pid, action);
      await refreshApprovalQueue();
    } catch (err: any) {
      alert(err?.message || "Lỗi cập nhật trạng thái duyệt");
    } finally {
      setBusyApprovalId(null);
    }
  };

  const loadCNHunter = async (forceRefresh: boolean = false) => {
    setLoadingCN(true);
    try {
      const data = await getChineseViralSources(forceRefresh);
      if (data) setCnData(data);
    } finally {
      setLoadingCN(false);
    }
  };

  useEffect(() => {
    if (showCNHunter && !cnData) {
      loadCNHunter(false);
    }
  }, [showCNHunter]);

  const applyCNStoryToStudio = (item: ViralCNStoryItem) => {
    setNewTopic(item.topic_prompt);
    if (item.recommended_style) setSelectedStyle(item.recommended_style);
    if (item.blueprint) setStoryBlueprint(item.blueprint);
    setShowCNHunter(false);
  };

  const handleAdaptExternalStory = async () => {
    if (!adaptInput.trim()) return;
    setIsAdapting(true);
    try {
      const adapted = await adaptExternalStory(adaptInput.trim());
      if (adapted?.topic_prompt) {
        setNewTopic(
          `${adapted.topic_prompt}\nHook 3s: ${adapted.hook_3s || ""}\nTwist: ${adapted.twist_summary || ""}\nKim Cú: ${adapted.golden_quote || ""}`.trim()
        );
        if (adapted.blueprint) setStoryBlueprint(adapted.blueprint);
        if (adapted.recommended_style) setSelectedStyle(adapted.recommended_style as VideoStyleMode);
        setAdaptInput("");
        setShowCNHunter(false);
      }
    } catch (err: any) {
      alert(err?.message || "Lỗi chuyển thể bài viết Trung Quốc");
    } finally {
      setIsAdapting(false);
    }
  };

  // AutoPilot Batch Factory & Autonomous 5-Channel Queue
  const [showAutoPilot, setShowAutoPilot] = useState(false);
  const [batchTopicsText, setBatchTopicsText] = useState("");
  const [isBrainstorming, setIsBrainstorming] = useState(false);
  const [isLaunchingBatch, setIsLaunchingBatch] = useState(false);
  const [campaigns, setCampaigns] = useState<AutoPilotCampaign[]>([]);

  const toggleAutoPubPlatform = (plat: string) => {
    setAutoPubPlatforms((prev) =>
      prev.includes(plat) ? prev.filter((p) => p !== plat) : [...prev, plat]
    );
  };

  useEffect(() => {
    if (!showAutoPilot) return;
    let timer: NodeJS.Timeout | null = null;
    const pollCamps = async () => {
      const list = await getAutoPilotCampaigns();
      setCampaigns(list);
      if (list.some((c) => c.status === "RUNNING" || c.status === "QUEUED")) {
        timer = setTimeout(pollCamps, 3000);
      }
    };
    pollCamps();
    return () => {
      if (timer) clearTimeout(timer);
    };
  }, [showAutoPilot]);

  const handleBrainstormBatch = async () => {
    setIsBrainstorming(true);
    try {
      const ideas = await suggestAutoPilotTopics(selectedStyle, 4);
      if (ideas.length > 0) setBatchTopicsText(ideas.join("\n"));
    } finally {
      setIsBrainstorming(false);
    }
  };

  const handleLaunchAutoPilotBatch = async () => {
    const lines = batchTopicsText
      .split("\n")
      .map((l) => l.trim())
      .filter(Boolean);
    if (lines.length === 0) return;
    setIsLaunchingBatch(true);
    try {
      if (autoPubPlatforms.includes("webhook")) {
        await connectWebhookConfig("local").catch(() => {});
      }
      await createAutoPilotCampaign({
        topics: lines,
        video_style: selectedStyle,
        depth_mode: depthMode,
        brand_name: brandName.trim() || activeStyleCfg.defaultBrand,
        platforms: autoPubPlatforms.length > 0 ? autoPubPlatforms : ["tiktok", "youtube", "instagram", "facebook", "webhook"],
        affiliate_url: affiliateUrl.trim(),
        storefront_url: storefrontUrl.trim(),
      });
      setBatchTopicsText("");
      setCampaigns(await getAutoPilotCampaigns());
    } catch (err: any) {
      alert(err?.message || "Lỗi khởi chạy AutoPilot");
    } finally {
      setIsLaunchingBatch(false);
    }
  };

  const activeStyleCfg = STYLE_MODES.find((m) => m.id === selectedStyle) || STYLE_MODES[0];

  const autoOpenedForProjectRef = useRef<string | null>(null);

  // Persist user's custom brand name in browser localStorage
  useEffect(() => {
    const savedBrand = window.localStorage.getItem("tkh_brand_name");
    if (savedBrand && savedBrand.trim()) {
      setBrandName(savedBrand);
    }
  }, []);

  const handleBrandChange = (val: string) => {
    setBrandName(val);
    window.localStorage.setItem("tkh_brand_name", val);
  };

  // Poll project state automatically during GENERATING_ASSETS and RENDERING (including 1-Click auto_render!)
  useEffect(() => {
    let pollTimer: NodeJS.Timeout | null = null;
    let isMounted = true;

    async function fetchPreview() {
      const health = await checkApiHealth();
      if (!isMounted) return;
      setApiStatus(health ? "connected" : "disconnected");

      try {
        const data = await getProjectPreview(projectId);
        if (!isMounted) return;

        setProjectData(data);
        setSeoTitle(data.seo_title || data.title);
        setSeoDescription(data.seo_description || "");
        setHashtags(data.hashtags || []);
        setScenes(data.scenes || []);
        setLoading(false);

        if (data.latest_video_url) {
          setRenderedVideoUrl(data.latest_video_url);
        }

        if (data.status === "GENERATING_ASSETS") {
          setRenderStatus("IDLE");
          pollTimer = setTimeout(fetchPreview, 2500);
        } else if (data.status === "RENDERING") {
          setRenderStatus("RENDERING");
          setRenderProgress(data.render_progress || 15);
          pollTimer = setTimeout(fetchPreview, 2000);
        } else if (data.status === "COMPLETED" && data.latest_video_url) {
          setRenderStatus("COMPLETED");
          setRenderProgress(100);
          setRenderedVideoUrl(data.latest_video_url);
          if (data.auto_render && autoOpenedForProjectRef.current !== data.project_id && projectId !== "latest") {
            autoOpenedForProjectRef.current = data.project_id;
            setIsRenderModalOpen(true);
          }
        } else if (data.status === "FAILED") {
          setRenderStatus("FAILED");
          setRenderError(data.render_error || "Quá trình xử lý gặp sự cố.");
        }
      } catch (err: any) {
        console.error("Failed to load preview:", err);
        if (isMounted) setLoading(false);
      }
    }

    setLoading(true);
    fetchPreview();

    return () => {
      isMounted = false;
      if (pollTimer) clearTimeout(pollTimer);
    };
  }, [projectId]);

  const handleUpdateSceneText = async (sceneId: string, newText: string, regenVoice: boolean) => {
    try {
      setUpdatingSceneId(sceneId);
      const updated = await updateScene(sceneId, {
        narrative_text: newText,
        regenerate_voice: regenVoice,
      });
      setScenes((prev) => prev.map((sc) => (sc.id === sceneId ? { ...sc, ...updated } : sc)));
    } catch (err: any) {
      alert(`Lỗi khi cập nhật lời thoại: ${err.message}`);
    } finally {
      setUpdatingSceneId(null);
    }
  };

  const handleRegenerateImage = async (
    sceneId: string,
    customPrompt?: string,
    slidePatch?: SlideDataSpec
  ) => {
    try {
      setRegeneratingImageId(sceneId);
      const updated = await updateScene(sceneId, {
        visual_prompt: customPrompt,
        slide_data: slidePatch,
        regenerate_image: true,
      });
      setScenes((prev) => prev.map((sc) => (sc.id === sceneId ? { ...sc, ...updated } : sc)));
    } catch (err: any) {
      alert(`Lỗi khi vẽ lại slide: ${err.message}`);
    } finally {
      setRegeneratingImageId(null);
    }
  };

  const handleStartRender = async () => {
    if (!projectData?.project_id) return;
    const targetProjId = projectData.project_id;
    try {
      setIsRenderModalOpen(true);
      setRenderStatus("RENDERING");
      setRenderProgress(8);
      setRenderError(undefined);

      await triggerRender(targetProjId);

      subscribeRenderStatus(
        targetProjId,
        (payload) => {
          setRenderProgress(payload.progress_percentage);
          if (payload.status === "COMPLETED") {
            setRenderStatus("COMPLETED");
            setRenderedVideoUrl(payload.output_video_url);
          } else if (payload.status === "FAILED") {
            setRenderStatus("FAILED");
            setRenderError(payload.error_message);
          }
        },
        (videoUrl) => {
          setRenderStatus("COMPLETED");
          setRenderProgress(100);
          setRenderedVideoUrl(videoUrl);
        },
        (err) => {
          console.warn("SSE stream closed:", err);
        }
      );
    } catch (err: any) {
      setRenderStatus("FAILED");
      setRenderError(err.message || "Lỗi khi kích hoạt tiến trình xuất video.");
    }
  };

  const handleLaunchGeneration = async (autoRenderNow: boolean) => {
    if (!newTopic.trim()) return;
    try {
      setIsGenerating(true);
      setRenderedVideoUrl(undefined);
      setRenderError(undefined);
      setRenderProgress(0);
      setRenderStatus("IDLE");

      const res = await generateProject({
        topic: newTopic.trim(),
        ratio: newRatio,
        video_style: selectedStyle,
        depth_mode: depthMode,
        brand_name: brandName.trim() || activeStyleCfg.defaultBrand,
        auto_render: autoRenderNow,
        story_blueprint: storyBlueprint,
        affiliate_url: affiliateUrl.trim() || undefined,
        storefront_url: storefrontUrl.trim() || undefined,
        cta_keyword: selectedStyle === "fintech" ? "VIP" : "IN4",
        auto_publish_platforms: autoPubPlatforms.length > 0 ? autoPubPlatforms : undefined,
      });
      setProjectId(res.project_id);
      setNewTopic("");
    } catch (err: any) {
      alert(`Lỗi khi khởi tạo video: ${err.message}`);
    } finally {
      setIsGenerating(false);
    }
  };

  if (loading && !projectData) {
    return (
      <div className="min-h-screen bg-[#050810] flex flex-col items-center justify-center gap-3 text-slate-300">
        <RefreshCw className="w-8 h-8 animate-spin text-amber-400" />
        <span className="text-sm font-medium">Đang khởi động TKH Capital Studio...</span>
      </div>
    );
  }

  const isBusyPipeline =
    projectData?.status === "GENERATING_ASSETS" || projectData?.status === "RENDERING";

  return (
    <div className="min-h-screen bg-[#050810] text-slate-100 flex flex-col">
      <Navbar
        title={projectData?.title || "TKH CAPITAL Studio"}
        brandName={brandName || "TKH CAPITAL"}
        ratio={projectData?.target_ratio || "9:16"}
        apiStatus={apiStatus}
        onRenderClick={handleStartRender}
        hasRenderedVideo={Boolean(renderedVideoUrl)}
        onWatchVideoClick={() => setIsRenderModalOpen(true)}
        isRendering={renderStatus === "RENDERING" || projectData?.status === "RENDERING"}
        renderProgress={renderProgress}
      />

      <main className="flex-1 p-6 max-w-[1720px] w-full mx-auto flex flex-col gap-6">
        {/* 1-CLICK MULTI-GENRE AI VIDEO & ANIMATION STUDIO */}
        <section className="bg-gradient-to-b from-slate-900/90 to-[#080E1C] border border-amber-500/25 rounded-2xl p-5 shadow-2xl shadow-black/50 flex flex-col gap-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Clapperboard className="w-4 h-4 text-amber-400" />
              <h2 className="text-sm font-extrabold tracking-wide text-white uppercase">
                AI Video &amp; Animation Studio Đa Thể Loại ({activeStyleCfg.label})
              </h2>
            </div>
            <span className="text-[11px] text-slate-400">
              {activeStyleCfg.desc}
            </span>
          </div>

          {/* 8-Mode Genre Selector Cards (Real Cinema & Ghibli 2D first!) */}
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-2">
            {STYLE_MODES.map((mode) => {
              const active = selectedStyle === mode.id;
              const ModeIcon =
                mode.id === "stick_explainer"
                  ? PenTool
                  : mode.id === "book_insight"
                  ? FileText
                  : mode.id === "dark_authority"
                  ? Flame
                  : mode.id === "real_cinema"
                  ? Camera
                  : mode.id === "ghibli_2d"
                  ? Palette
                  : mode.id === "affiliate_haul"
                  ? ShoppingBag
                  : mode.id === "pixar_3d"
                  ? Wand2
                  : mode.id === "anime_cinematic"
                  ? Sparkles
                  : mode.id === "doodle_2d"
                  ? PenTool
                  : mode.id === "docu_cinema"
                  ? Film
                  : TrendingUp;
              return (
                <button
                  key={mode.id}
                  type="button"
                  onClick={() => {
                    setSelectedStyle(mode.id);
                    if (!window.localStorage.getItem("tkh_brand_name")) {
                      setBrandName(mode.defaultBrand);
                    }
                  }}
                  className={`text-left p-2.5 rounded-xl border transition-all flex flex-col gap-1 ${
                    active
                      ? "bg-amber-500/15 border-amber-400 shadow-lg shadow-amber-500/10"
                      : "bg-[#050810]/80 border-slate-800 hover:border-slate-700 text-slate-300"
                  }`}
                >
                  <div className="flex items-center justify-between gap-1">
                    <span className={`text-[11px] font-extrabold flex items-center gap-1.5 ${active ? "text-amber-300" : "text-white"}`}>
                      <ModeIcon className="w-3.5 h-3.5 shrink-0" />
                      {mode.label}
                    </span>
                  </div>
                  <span className="text-[9px] font-mono uppercase tracking-wider text-amber-400/90">
                    {mode.badge}
                  </span>
                </button>
              );
            })}
          </div>

          <textarea
            rows={3}
            placeholder={activeStyleCfg.placeholder}
            value={newTopic}
            onChange={(e) => setNewTopic(e.target.value)}
            className="w-full bg-[#050810] border border-slate-800 focus:border-amber-500 rounded-xl p-3.5 text-sm text-slate-100 placeholder-slate-500 focus:outline-none leading-relaxed transition-colors"
          />

          {/* Quick Topic Chips + AutoPilot Factory Toggle */}
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-[11px] text-slate-500 font-medium">Gợi ý tự nhiên 1-chạm:</span>
              {activeStyleCfg.presets.map((preset, idx) => (
                <button
                  key={idx}
                  type="button"
                  onClick={() => setNewTopic(preset)}
                  className="text-[11px] px-2.5 py-1 rounded-full bg-slate-900 hover:bg-slate-800 text-slate-300 border border-slate-800 hover:border-amber-500/40 transition-all truncate max-w-md"
                >
                  {preset}
                </button>
              ))}
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={() => setShowCNHunter((v) => !v)}
                className={`px-3 py-1.5 rounded-xl text-xs font-extrabold flex items-center gap-1.5 border transition-all ${
                  showCNHunter
                    ? "bg-rose-500/20 border-rose-400 text-rose-200"
                    : "bg-rose-950/60 border-rose-500/40 text-rose-200 hover:border-rose-400"
                }`}
              >
                <Flame className="w-3.5 h-3.5" />
                <span>🔥 Săn Kịch Bản Triệu View Trung Quốc (Douyin • Zhihu • B站)</span>
              </button>
              <button
                type="button"
                onClick={() => setShowApprovals((v) => !v)}
                className={`px-3 py-1.5 rounded-xl text-xs font-extrabold flex items-center gap-1.5 border transition-all ${
                  showApprovals
                    ? "bg-sky-500/20 border-sky-400 text-sky-200"
                    : "bg-sky-950/60 border-sky-500/40 text-sky-200 hover:border-sky-400"
                }`}
              >
                <ShieldCheck className="w-3.5 h-3.5" />
                <span>
                  🛡️ Cổng Duyệt 10s Telegram ({(approvalData?.approvals || []).filter((a) => a.approval_status === "PENDING_APPROVAL").length} chờ duyệt)
                </span>
              </button>
              <button
                type="button"
                onClick={() => setShowAutoPilot((v) => !v)}
                className={`px-3 py-1.5 rounded-xl text-xs font-extrabold flex items-center gap-1.5 border transition-all ${
                  showAutoPilot
                    ? "bg-emerald-500/20 border-emerald-400 text-emerald-200"
                    : "bg-indigo-950/60 border-indigo-500/40 text-indigo-200 hover:border-indigo-400"
                }`}
              >
                <Bot className="w-3.5 h-3.5" />
                <span>🤖 Trạm AutoPilot Hàng Loạt &amp; Tự Đăng 5 Kênh</span>
              </button>
            </div>
          </div>

          {showCNHunter && (
            <div className="p-4 rounded-xl bg-slate-950/95 border border-rose-500/35 flex flex-col gap-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h3 className="text-xs font-extrabold text-rose-300 uppercase flex items-center gap-1.5">
                    <Globe className="w-3.5 h-3.5" />
                    Kho Săn Kịch Bản Triệu View Trung Quốc (Douyin • Zhihu Diêm Tuyển • Bilibili • Tiểu Hồng Thư)
                  </h3>
                  <p className="text-[11px] text-slate-400">
                    Mỗi cốt truyện đều có sẵn Hook 3s dị thường, Vật chứng cài cắm, Cú Lật Kèo 180° và Kim Cú (金句) Việt hóa sâu sắc — bấm 1 chạm để nạp vào biên kịch 3 tầng!
                  </p>
                </div>
                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    onClick={() => setCnTab("vault")}
                    className={`px-2.5 py-1 rounded-lg text-[11px] font-bold ${
                      cnTab === "vault" ? "bg-rose-600 text-white" : "bg-slate-900 text-slate-400 hover:text-white"
                    }`}
                  >
                    💎 Kho 10 Cốt Truyện Triệu View
                  </button>
                  <button
                    type="button"
                    onClick={() => setCnTab("live")}
                    className={`px-2.5 py-1 rounded-lg text-[11px] font-bold ${
                      cnTab === "live" ? "bg-rose-600 text-white" : "bg-slate-900 text-slate-400 hover:text-white"
                    }`}
                  >
                    ⚡ Trend Trung Đang Nóng ({cnData?.live_count || 0})
                  </button>
                  <button
                    type="button"
                    onClick={() => setCnTab("adapt")}
                    className={`px-2.5 py-1 rounded-lg text-[11px] font-bold ${
                      cnTab === "adapt" ? "bg-rose-600 text-white" : "bg-slate-900 text-slate-400 hover:text-white"
                    }`}
                  >
                    📋 Dán Link / Bài Trung Chuyển Thể
                  </button>
                  <button
                    type="button"
                    disabled={loadingCN}
                    onClick={() => loadCNHunter(true)}
                    className="p-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 text-slate-300 border border-slate-800"
                    title="Săn trend Trung mới nhất"
                  >
                    <RefreshCw className={`w-3.5 h-3.5 ${loadingCN ? "animate-spin text-rose-400" : ""}`} />
                  </button>
                </div>
              </div>

              {loadingCN && !cnData ? (
                <div className="py-6 text-center text-xs text-slate-400 flex items-center justify-center gap-2">
                  <RefreshCw className="w-4 h-4 animate-spin text-rose-400" />
                  Đang kéo bảng xếp hạng Zhihu Hot, Douyin Hot &amp; Bilibili Popular...
                </div>
              ) : cnTab === "adapt" ? (
                <div className="flex flex-col gap-2">
                  <textarea
                    rows={3}
                    placeholder="Dán thẳng link bài Zhihu / Douyin / Bilibili / Tiểu Hồng Thư HOẶC copy đoạn truyện tiếng Trung/Việt vào đây để AI tách Hook + Twist 180° + Kim Cú..."
                    value={adaptInput}
                    onChange={(e) => setAdaptInput(e.target.value)}
                    className="w-full bg-slate-900 border border-slate-800 rounded-xl p-3 text-xs text-slate-100 placeholder-slate-500 focus:outline-none focus:border-rose-500"
                  />
                  <button
                    type="button"
                    disabled={isAdapting || !adaptInput.trim()}
                    onClick={handleAdaptExternalStory}
                    className="self-end px-4 py-2 rounded-xl bg-rose-600 hover:bg-rose-500 disabled:opacity-40 text-white text-xs font-extrabold flex items-center gap-1.5"
                  >
                    {isAdapting ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Sparkles className="w-3.5 h-3.5" />}
                    <span>✨ Việt Hóa &amp; Bơm Twist Đỉnh Cao Vào Studio</span>
                  </button>
                </div>
              ) : (
                <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5 max-h-80 overflow-y-auto pr-1">
                  {((cnTab === "vault" ? cnData?.vault_stories : cnData?.live_trends) || []).map((st) => (
                    <div
                      key={st.id}
                      className="p-3 rounded-xl bg-slate-900/90 border border-slate-800 hover:border-rose-500/40 flex flex-col justify-between gap-2 transition-all"
                    >
                      <div className="flex flex-col gap-1">
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-rose-950/70 text-rose-300 border border-rose-500/30">
                            {st.source_badge}
                          </span>
                          <span className="text-[10px] font-mono text-amber-300 uppercase">{st.recommended_style}</span>
                        </div>
                        <h4 className="text-xs font-extrabold text-white">{st.title || st.vn_title}</h4>
                        <p className="text-[11px] text-slate-300 leading-relaxed">
                          <strong className="text-amber-300">Hook 3s:</strong> {st.hook_3s}
                        </p>
                        {st.twist_summary && (
                          <p className="text-[11px] text-emerald-300/90 leading-relaxed line-clamp-2">
                            <strong>Twist 180°:</strong> {st.twist_summary}
                          </p>
                        )}
                        {st.golden_quote && (
                          <p className="text-[11px] italic text-indigo-300">“{st.golden_quote}”</p>
                        )}
                      </div>
                      <button
                        type="button"
                        onClick={() => applyCNStoryToStudio(st)}
                        className="w-full py-1.5 rounded-lg bg-rose-600/25 hover:bg-rose-600/45 border border-rose-500/40 text-rose-100 text-[11px] font-extrabold transition-all"
                      >
                        ⚡ Nạp Cốt Truyện Này Vào Studio (Đúng Twist &amp; Phong Cách)
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {showApprovals && (
            <div className="p-4 rounded-xl bg-slate-950/95 border border-sky-500/35 flex flex-col gap-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h3 className="text-xs font-extrabold text-sky-300 uppercase flex items-center gap-1.5">
                    <ShieldCheck className="w-4 h-4" />
                    Cổng Duyệt Nhanh 10 Giây (Telegram Bot + Khóa Public Trước Khi APPROVED) &amp; Image Router
                  </h3>
                  <p className="text-[11px] text-slate-400">
                    Video 60 FPS xuất xong sẽ giữ ở trạng thái <strong className="text-amber-300">PENDING_APPROVAL</strong> kèm 3 bộ Metadata chống trùng lặp (YT Shorts / TikTok / IG Reels) — chỉ đẩy đăng khi anh bấm duyệt trên Telegram hoặc tại đây.
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => setShowTgConfig((v) => !v)}
                    className="px-2.5 py-1 rounded-lg bg-sky-600/25 hover:bg-sky-600/40 border border-sky-500/40 text-sky-200 text-[11px] font-bold"
                  >
                    {approvalData?.telegram.configured ? "✅ Đã nối Telegram Bot" : "🔗 Gắn Telegram Bot"}
                  </button>
                  <button
                    type="button"
                    onClick={refreshApprovalQueue}
                    className="p-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 border border-slate-800 text-slate-300"
                    title="Làm mới hàng duyệt"
                  >
                    <RefreshCw className="w-3.5 h-3.5" />
                  </button>
                </div>
              </div>

              {/* ImageProviderRouter Live Strip */}
              {approvalData?.image_router?.providers && (
                <div className="flex flex-wrap items-center gap-1.5 p-2 rounded-lg bg-slate-900/90 border border-slate-800 text-[10px]">
                  <span className="font-bold text-slate-400 mr-1">🖼️ Chuỗi Image Router:</span>
                  {approvalData.image_router.providers.map((p) => (
                    <span
                      key={p.provider}
                      className={`px-2 py-0.5 rounded-full font-mono border ${
                        p.state === "ready"
                          ? "bg-emerald-950/70 text-emerald-300 border-emerald-700/60"
                          : p.state === "quota_cooldown"
                          ? "bg-amber-950/70 text-amber-300 border-amber-700/60"
                          : p.state === "circuit_open"
                          ? "bg-rose-950/70 text-rose-300 border-rose-700/60"
                          : "bg-slate-950 text-slate-500 border-slate-800"
                      }`}
                      title={p.cooldown_until_ict ? `Cooldown đến ${p.cooldown_until_ict}` : p.last_error || p.state}
                    >
                      {p.provider}: {p.state === "quota_cooldown" ? `429→${p.cooldown_until_ict || "07:00 ICT"}` : p.state}
                    </span>
                  ))}
                </div>
              )}

              {showTgConfig && (
                <div className="p-3 rounded-xl bg-slate-900 border border-sky-500/40 flex flex-wrap items-center gap-2">
                  <input
                    type="password"
                    placeholder="TELEGRAM_BOT_TOKEN (từ @BotFather)"
                    value={tgBotToken}
                    onChange={(e) => setTgBotToken(e.target.value)}
                    className="flex-1 min-w-[200px] bg-slate-950 border border-slate-800 rounded px-2.5 py-1.5 text-xs text-white"
                  />
                  <input
                    type="text"
                    placeholder="TELEGRAM_CHAT_ID (VD: 123456789)"
                    value={tgChatId}
                    onChange={(e) => setTgChatId(e.target.value)}
                    className="w-48 bg-slate-950 border border-slate-800 rounded px-2.5 py-1.5 text-xs text-white"
                  />
                  <button
                    type="button"
                    onClick={handleSaveTelegram}
                    className="px-3 py-1.5 rounded-lg bg-sky-600 hover:bg-sky-500 text-white text-xs font-bold"
                  >
                    Lưu Telegram
                  </button>
                </div>
              )}

              <div className="flex flex-col gap-2 max-h-96 overflow-y-auto pr-1">
                {(approvalData?.approvals || []).length === 0 ? (
                  <div className="text-center py-4 text-xs text-slate-500">
                    Chưa có video nào trong hàng duyệt. Hãy bấm tạo &amp; xuất video để nhận thẻ duyệt 10 giây tự động!
                  </div>
                ) : (
                  (approvalData?.approvals || []).map((rec) => {
                    const badgeCls =
                      rec.approval_status === "PUBLISHED"
                        ? "bg-emerald-950 text-emerald-300 border-emerald-700"
                        : rec.approval_status === "APPROVED"
                        ? "bg-sky-950 text-sky-300 border-sky-700"
                        : rec.approval_status === "PENDING_APPROVAL"
                        ? "bg-amber-950 text-amber-300 border-amber-600"
                        : rec.approval_status === "RERENDERING"
                        ? "bg-indigo-950 text-indigo-300 border-indigo-700"
                        : "bg-rose-950 text-rose-300 border-rose-700";
                    return (
                      <div key={rec.project_id} className="p-3 rounded-xl bg-slate-900/90 border border-slate-800 flex flex-col gap-2 text-xs">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex items-center gap-2">
                            <span className={`px-2 py-0.5 rounded-full text-[10px] font-mono font-bold border ${badgeCls}`}>
                              {rec.approval_status}
                            </span>
                            <span className="font-extrabold text-white">{rec.title}</span>
                            <span className="text-[10px] font-mono text-slate-400">
                              {rec.tech_specs?.resolution || "1080x1920"} • {rec.tech_specs?.fps || 60}fps • {rec.tech_specs?.duration || 0}s
                            </span>
                          </div>
                          <a href={rec.video_url} target="_blank" rel="noreferrer" className="text-[11px] font-bold text-amber-300 hover:underline">
                            Xem Preview MP4 ↗
                          </a>
                        </div>

                        <div className="grid grid-cols-1 md:grid-cols-3 gap-2 text-[11px]">
                          <div className="p-2 rounded-lg bg-slate-950 border border-slate-800/80">
                            <strong className="text-rose-300">🪝 Hook:</strong>{" "}
                            <span className="text-slate-300 line-clamp-2">{rec.hook_text || "—"}</span>
                          </div>
                          <div className="p-2 rounded-lg bg-slate-950 border border-slate-800/80">
                            <strong className="text-amber-300">⚡ Twist:</strong>{" "}
                            <span className="text-slate-300 line-clamp-2">{rec.twist_text || "—"}</span>
                          </div>
                          <div className="p-2 rounded-lg bg-slate-950 border border-slate-800/80">
                            <strong className="text-emerald-300">💎 Kim Cú:</strong>{" "}
                            <span className="text-slate-300 line-clamp-2">{rec.golden_quote_text || "—"}</span>
                          </div>
                        </div>

                        {rec.platform_metadata && Object.keys(rec.platform_metadata).length > 0 && (
                          <div className="grid grid-cols-1 md:grid-cols-3 gap-2 text-[10px] text-slate-400">
                            {(["youtube", "tiktok", "instagram"] as const).map((plat) => (
                              <div key={plat} className="p-2 rounded bg-slate-950/70 border border-slate-800/60">
                                <span className="uppercase font-bold text-indigo-300">{plat}:</span>{" "}
                                <span className="text-slate-200">{rec.platform_metadata?.[plat]?.title || "—"}</span>
                              </div>
                            ))}
                          </div>
                        )}

                        <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                          <span className="text-[10px] text-slate-400">{rec.telegram_delivery_note}</span>
                          <div className="flex items-center gap-1.5">
                            <button
                              type="button"
                              disabled={busyApprovalId === rec.project_id || rec.approval_status === "PUBLISHED"}
                              onClick={() => handleApprovalAction(rec.project_id, "approve")}
                              className="px-2.5 py-1 rounded-lg bg-emerald-600/30 hover:bg-emerald-600/50 disabled:opacity-40 border border-emerald-500/50 text-emerald-200 text-[11px] font-bold"
                            >
                              ✅ Duyệt đăng 3 sàn
                            </button>
                            <button
                              type="button"
                              disabled={busyApprovalId === rec.project_id}
                              onClick={() => handleApprovalAction(rec.project_id, "rerender")}
                              className="px-2.5 py-1 rounded-lg bg-amber-600/25 hover:bg-amber-600/45 disabled:opacity-40 border border-amber-500/40 text-amber-200 text-[11px] font-bold"
                            >
                              🔄 Render lại
                            </button>
                            <button
                              type="button"
                              disabled={busyApprovalId === rec.project_id}
                              onClick={() => handleApprovalAction(rec.project_id, "reject")}
                              className="px-2.5 py-1 rounded-lg bg-rose-600/25 hover:bg-rose-600/45 disabled:opacity-40 border border-rose-500/40 text-rose-200 text-[11px] font-bold"
                            >
                              ❌ Hủy bỏ
                            </button>
                          </div>
                        </div>
                      </div>
                    );
                  })
                )}
              </div>
            </div>
          )}

          {showAutoPilot && (
            <div className="p-4 rounded-xl bg-slate-950/95 border border-emerald-500/35 flex flex-col gap-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h3 className="text-xs font-extrabold text-emerald-300 uppercase">
                    🤖 Nhà Máy AutoPilot Tự Nghĩ Kịch Bản → Render 60FPS Tràn Viền → Tự Đăng 5 Trang
                  </h3>
                  <p className="text-[11px] text-slate-400">
                    Mỗi dòng là 1 bộ phim ngắn / hoạt hình / vlog. Hệ thống tự lên kịch bản văn nói đời thực, dựng 60 FPS không lộ AI và bắn thẳng lên TikTok, YouTube Shorts, IG Reels, FB Reels &amp; Webhook.
                  </p>
                </div>
                <button
                  type="button"
                  disabled={isBrainstorming}
                  onClick={handleBrainstormBatch}
                  className="px-3 py-1.5 rounded-lg bg-amber-500/20 hover:bg-amber-500/30 border border-amber-400/40 text-amber-200 text-xs font-bold flex items-center gap-1.5"
                >
                  {isBrainstorming ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Sparkles className="w-3.5 h-3.5" />}
                  <span>✨ AI Tự Nghĩ 4 Kịch Bản ({activeStyleCfg.label})</span>
                </button>
              </div>

              <textarea
                rows={4}
                placeholder="Nhập danh sách ý tưởng (mỗi dòng 1 video) hoặc bấm nút 'AI Tự Nghĩ 4 Kịch Bản' ở góc phải..."
                value={batchTopicsText}
                onChange={(e) => setBatchTopicsText(e.target.value)}
                className="w-full bg-slate-900 border border-slate-800 rounded-xl p-3 text-xs text-slate-100 placeholder-slate-500 focus:outline-none focus:border-emerald-500"
              />

              <div className="flex justify-end">
                <button
                  type="button"
                  disabled={isLaunchingBatch || !batchTopicsText.trim()}
                  onClick={handleLaunchAutoPilotBatch}
                  className="px-4 py-2 rounded-xl bg-gradient-to-r from-emerald-500 to-teal-500 hover:opacity-95 disabled:opacity-40 text-slate-950 text-xs font-extrabold flex items-center gap-2"
                >
                  {isLaunchingBatch ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Zap className="w-3.5 h-3.5 fill-slate-950" />}
                  <span>🚀 Chạy Hàng Đợi Sản Xuất &amp; Tự Đăng Tự Động</span>
                </button>
              </div>

              {campaigns.length > 0 && (
                <div className="flex flex-col gap-2 pt-2 border-t border-slate-800">
                  {campaigns.slice(0, 3).map((camp) => (
                    <div key={camp.campaign_id} className="p-2.5 rounded-lg bg-slate-900/90 border border-slate-800 text-[11px] flex flex-col gap-1.5">
                      <div className="flex items-center justify-between">
                        <span className="font-bold text-white">
                          Chiến dịch #{camp.campaign_id.slice(-5)} • {camp.video_style} • Kênh: {camp.platforms.join(", ")}
                        </span>
                        <span className="font-mono text-emerald-400 font-bold">
                          {camp.completed_count}/{camp.total_count} Hoàn tất ({camp.status})
                        </span>
                      </div>
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-1.5">
                        {camp.items.map((it) => (
                          <div key={it.item_id} className="flex items-center justify-between gap-2 bg-slate-950 px-2.5 py-1.5 rounded border border-slate-800/80">
                            <span className="truncate text-slate-300">[{it.slot}] {it.topic}</span>
                            {it.video_url ? (
                              <a href={it.video_url} target="_blank" rel="noreferrer" className="shrink-0 text-emerald-400 font-bold hover:underline">
                                Xem 60FPS ↗
                              </a>
                            ) : (
                              <span className="shrink-0 text-amber-300 font-mono text-[10px]">{it.status}</span>
                            )}
                          </div>
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* Affiliate Funnel & Omnichannel Auto-Publish Bar */}
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-2.5 p-3 rounded-xl bg-[#050810]/90 border border-slate-800/90">
            <div className="lg:col-span-3 flex items-center gap-2">
              <span className="text-[11px] text-emerald-400 font-bold shrink-0">🔗 Link Affiliate:</span>
              <input
                type="text"
                placeholder="https://s.shopee.vn/..."
                value={affiliateUrl}
                onChange={(e) => setAffiliateUrl(e.target.value)}
                className="w-full bg-slate-900/90 border border-slate-800 rounded-lg px-2.5 py-1.5 text-xs text-slate-200 placeholder-slate-600 focus:outline-none focus:border-emerald-500"
              />
            </div>
            <div className="lg:col-span-3 flex items-center gap-2">
              <span className="text-[11px] text-amber-300 font-bold shrink-0">🛍️ Bio Storefront:</span>
              <input
                type="text"
                placeholder="https://collshp.com/..."
                value={storefrontUrl}
                onChange={(e) => setStorefrontUrl(e.target.value)}
                className="w-full bg-slate-900/90 border border-slate-800 rounded-lg px-2.5 py-1.5 text-xs text-slate-200 placeholder-slate-600 focus:outline-none focus:border-amber-500"
              />
            </div>
            <div className="lg:col-span-6 flex flex-wrap items-center justify-between gap-2">
              <span className="text-[11px] text-slate-400 font-semibold flex items-center gap-1">
                <Share2 className="w-3.5 h-3.5 text-pink-400" />
                Tự đăng khi xuất:
              </span>
              <div className="flex flex-wrap items-center gap-1.5">
                {[
                  { id: "tiktok", lbl: "TikTok" },
                  { id: "youtube", lbl: "YT Shorts" },
                  { id: "instagram", lbl: "IG Reels" },
                  { id: "facebook", lbl: "FB Reels" },
                  { id: "webhook", lbl: "Webhook/n8n" },
                ].map((ch) => {
                  const on = autoPubPlatforms.includes(ch.id);
                  return (
                    <button
                      key={ch.id}
                      type="button"
                      onClick={() => toggleAutoPubPlatform(ch.id)}
                      className={`px-2 py-1 rounded-md text-[10px] font-bold border transition-all ${
                        on
                          ? "bg-pink-600/30 border-pink-400 text-pink-200"
                          : "bg-slate-900 border-slate-800 text-slate-400 hover:border-slate-700"
                      }`}
                    >
                      {on ? "✓ " : "+ "}
                      {ch.lbl}
                    </button>
                  );
                })}
              </div>
            </div>
          </div>

          {/* Controls + 1-Click Action Bar */}
          <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-slate-800/80">
            <div className="flex flex-wrap items-center gap-3">
              {/* Story Blueprint Selector (Douyin Twist / Zhihu Awakening / Bilibili Fable) */}
              <div className="flex items-center gap-2 bg-[#050810] border border-slate-800 rounded-lg px-3 py-1.5">
                <span className="text-[11px] text-rose-400 font-bold">Khung Twist:</span>
                <select
                  value={storyBlueprint}
                  onChange={(e) => setStoryBlueprint(e.target.value)}
                  className="bg-transparent text-xs font-bold text-rose-200 focus:outline-none"
                >
                  <option value="auto" className="bg-slate-950">Tự động chọn khung hay nhất</option>
                  <option value="douyin_twist" className="bg-slate-950">Lật Kèo 180° (Douyin / Zhihu 1M+)</option>
                  <option value="zhihu_awakening" className="bg-slate-950">Tỉnh Ngộ Nhân Sinh (Zhihu 100K+)</option>
                  <option value="ghibli_fable" className="bg-slate-950">Cổ Tích Người Lớn (Bilibili / Ghibli)</option>
                  <option value="dark_biz_story" className="bg-slate-950">Thương Trường &amp; Lòng Người</option>
                  <option value="real_review_story" className="bg-slate-950">Storytelling Chia Sẻ Thật (XHS)</option>
                </select>
              </div>

              {/* Depth Selector */}
              <div className="flex items-center gap-2 bg-[#050810] border border-slate-800 rounded-lg px-3 py-1.5">
                <span className="text-[11px] text-slate-400 font-medium">Thời lượng:</span>
                <select
                  value={depthMode}
                  onChange={(e) => setDepthMode(e.target.value as "deep" | "quick")}
                  className="bg-transparent text-xs font-bold text-amber-300 focus:outline-none"
                >
                  <option value="deep" className="bg-slate-950">
                    Bản Chuyên Sâu (2.5–3.5 phút • ~18-22 slides y hệt HMK)
                  </option>
                  <option value="quick" className="bg-slate-950">
                    Bản Nhanh Cô Đọng (60–90 giây • ~10-12 slides)
                  </option>
                </select>
              </div>

              {/* Brand Name */}
              <div className="flex items-center gap-2 bg-[#050810] border border-slate-800 rounded-lg px-3 py-1.5">
                <span className="text-[11px] text-slate-400 font-medium">Tên kênh trên đỉnh Video:</span>
                <input
                  type="text"
                  value={brandName}
                  onChange={(e) => handleBrandChange(e.target.value.toUpperCase())}
                  className="bg-transparent text-xs font-extrabold text-white tracking-wider w-36 focus:outline-none"
                />
              </div>

              {/* Aspect Ratio */}
              <select
                value={newRatio}
                onChange={(e) => setNewRatio(e.target.value as "9:16" | "16:9" | "1:1")}
                className="bg-[#050810] border border-slate-800 text-xs text-slate-300 rounded-lg px-3 py-2 focus:outline-none"
              >
                <option value="9:16">9:16 (TikTok / Reels / Shorts)</option>
                <option value="16:9">16:9 (YouTube Ngang)</option>
                <option value="1:1">1:1 (Vuông)</option>
              </select>
            </div>

            {/* Action Buttons */}
            <div className="flex items-center gap-2.5">
              <button
                type="button"
                disabled={isGenerating || isBusyPipeline || !newTopic.trim()}
                onClick={() => handleLaunchGeneration(false)}
                className="px-4 py-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 disabled:opacity-40 text-slate-200 text-xs font-semibold flex items-center gap-1.5 border border-slate-700 transition-all"
              >
                <FileText className="w-3.5 h-3.5 text-slate-300" />
                <span>Soạn Slide Duyệt Trước</span>
              </button>

              <button
                type="button"
                disabled={isGenerating || isBusyPipeline || !newTopic.trim()}
                onClick={() => handleLaunchGeneration(true)}
                className="px-5 py-2.5 rounded-xl bg-gradient-to-r from-amber-400 via-yellow-500 to-amber-600 hover:from-amber-300 hover:to-amber-500 disabled:opacity-40 text-slate-950 text-xs font-extrabold flex items-center gap-2 shadow-lg shadow-amber-500/25 active:scale-95 transition-all"
              >
                {isGenerating || isBusyPipeline ? (
                  <RefreshCw className="w-4 h-4 animate-spin" />
                ) : (
                  <Zap className="w-4 h-4 fill-slate-950" />
                )}
                <span>⚡ Tạo &amp; Xuất Video Ngay (1-Click)</span>
              </button>
            </div>
          </div>
        </section>

        {/* Live Pipeline Status Banner */}
        {projectData?.status === "GENERATING_ASSETS" && (
          <div className="p-4 rounded-xl bg-amber-950/30 border border-amber-500/35 flex items-center justify-between gap-4 text-xs text-amber-200">
            <div className="flex items-center gap-3">
              <RefreshCw className="w-4 h-4 animate-spin text-amber-400 shrink-0" />
              <span>
                <strong>Bước 1/2 — Đang phân tích số liệu &amp; dựng bộ Slide {projectData.brand_name || "TKH CAPITAL"}:</strong>{" "}
                Hệ thống đang lấy dữ liệu thị trường mới nhất, viết kịch bản chuyên sâu, thu âm giọng đọc và vẽ các lớp đồ họa Dark Navy...
              </span>
            </div>
            <span className="font-mono text-amber-400 shrink-0">Đang xử lý...</span>
          </div>
        )}

        {projectData?.status === "RENDERING" && (
          <div className="p-4 rounded-xl bg-indigo-950/40 border border-indigo-500/40 flex flex-col gap-2 text-xs text-indigo-200">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2.5">
                <Sparkles className="w-4 h-4 animate-pulse text-amber-400" />
                <span>
                  <strong>Bước 2/2 — Đang ghép chuyển động đa lớp &amp; xuất MP4 Full HD (1080×1920):</strong>{" "}
                  Giữ cố định Header {projectData.brand_name}, lồng giọng đọc và nhạc nền...
                </span>
              </div>
              <span className="font-mono font-bold text-amber-300">{renderProgress}%</span>
            </div>
            <div className="w-full h-2 bg-slate-900 rounded-full overflow-hidden">
              <div
                className="h-full bg-gradient-to-r from-amber-400 to-indigo-500 transition-all duration-500"
                style={{ width: `${Math.max(8, renderProgress)}%` }}
              />
            </div>
          </div>
        )}

        {/* 2-Column Side-by-Side Review & Storyboard Layout */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 flex-1 min-h-[760px]">
          <div className="lg:col-span-5 h-[820px]">
            <ScriptEditor
              seoTitle={seoTitle}
              setSeoTitle={setSeoTitle}
              seoDescription={seoDescription}
              setSeoDescription={setSeoDescription}
              hashtags={hashtags}
              setHashtags={setHashtags}
              scenes={scenes}
              onUpdateSceneText={handleUpdateSceneText}
              updatingSceneId={updatingSceneId}
            />
          </div>

          <div className="lg:col-span-7 h-[820px]">
            <SceneMediaGrid
              scenes={scenes}
              videoStyle={projectData?.video_style || selectedStyle}
              onRegenerateImage={handleRegenerateImage}
              regeneratingImageId={regeneratingImageId}
              targetRatio={projectData?.target_ratio || "9:16"}
            />
          </div>
        </div>
      </main>

      {projectData && (
        <RenderModal
          isOpen={isRenderModalOpen}
          onClose={() => setIsRenderModalOpen(false)}
          progress={renderProgress}
          status={renderStatus}
          videoUrl={renderedVideoUrl}
          errorMessage={renderError}
          projectData={{
            ...projectData,
            seo_title: seoTitle,
            seo_description: seoDescription,
            hashtags: hashtags,
            scenes: scenes,
          }}
        />
      )}
    </div>
  );
}
