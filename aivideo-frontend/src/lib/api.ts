export const API_BASE_URL = (() => {
  const configured = (process.env.NEXT_PUBLIC_API_URL || "").trim();
  if (configured) return configured;
  if (
    typeof window !== "undefined" &&
    (window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1") &&
    window.location.port === "3000"
  ) {
    return "http://localhost:8000";
  }
  return "";
})();

export type VideoStyleMode =
  | "stick_explainer"
  | "book_insight"
  | "real_cinema"
  | "dark_authority"
  | "ghibli_2d"
  | "affiliate_haul"
  | "pixar_3d"
  | "anime_cinematic"
  | "doodle_2d"
  | "docu_cinema"
  | "fintech"
  | "broll";

export interface SlideDataSpec {
  chapter_tag?: string;
  eyebrow?: string;
  headline_line1?: string;
  headline_line2?: string;
  accent_tone?: "gold" | "coral" | "mint";
  layout_variant?: "hero_poster" | "centered_editorial" | "split_asymmetric" | "classic_left";
  visual_template?:
    | "ai_3d_metaphor"
    | "candlestick_chart"
    | "press_clipping"
    | "flow_pipeline"
    | "portfolio_treemap"
    | "waterfall_bridge"
    | "versus_split"
    | "timeline_milestones"
    | "bar_comparison"
    | "radial_gauge"
    | "matrix_40"
    | "index_pedestal"
    | "balance_scale"
    | "trend_chart"
    | "ecosystem_grid"
    | "dual_summary_cards"
    | "brand_outro";
  center_badge?: string;
  chart_items?: Array<{
    label: string;
    value_display: string;
    numeric_weight: number;
    tone: string;
  }>;
  chart_points?: number[];
  source_note?: string;
  bottom_metric?: string;
  bottom_unit?: string;
  bottom_badge?: string;
  // Creative AI Animation & Cinema metadata
  mode?: string;
  speaker_role?: "narrator" | "male_char" | "female_char";
  speaker_name?: string;
  camera_motion?: "zoom_in" | "zoom_out" | "pan_right" | "pan_left" | "tilt_up";
  action_prompt?: string;
  has_motion_clip?: boolean;
  bgm_mood?: "thriller" | "epic" | "fantasy" | "cheerful" | "emotional";
  character_bible?: string;
}

export interface SceneData {
  id: string;
  scene_order: number;
  narrative_text: string;
  visual_prompt: string;
  sfx_tag?: string;
  audio_url?: string;
  image_url?: string;
  slide_data?: SlideDataSpec | null;
  word_timestamps?: Array<{ word: string; start: number; end: number }>;
  duration_seconds: number;
}

export interface ProjectData {
  project_id: string;
  title: string;
  topic_keyword: string;
  target_ratio: string;
  video_style?: VideoStyleMode;
  depth_mode?: "deep" | "quick";
  brand_name?: string;
  auto_render?: boolean;
  status: string;
  latest_video_url?: string | null;
  render_progress?: number;
  render_error?: string | null;
  full_text: string;
  seo_title?: string;
  seo_description?: string;
  hashtags?: string[];
  scenes: SceneData[];
}

export interface RenderStatusPayload {
  project_id: string;
  render_job_id: string;
  progress_percentage: number;
  status: "RENDERING" | "COMPLETED" | "FAILED";
  output_video_url?: string;
  error_message?: string;
}

export async function checkApiHealth() {
  try {
    const res = await fetch(`${API_BASE_URL}/health`, { cache: "no-store" });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return await res.json();
  } catch (error) {
    console.warn("Backend API check failed:", error);
    return null;
  }
}

export interface GenerateProjectOptions {
  topic: string;
  ratio?: "9:16" | "16:9" | "1:1";
  video_style?: VideoStyleMode;
  depth_mode?: "deep" | "quick";
  brand_name?: string;
  auto_render?: boolean;
  story_blueprint?: string;
  affiliate_url?: string;
  storefront_url?: string;
  cta_keyword?: string;
  auto_publish_platforms?: string[];
}

export async function generateProject(
  topicOrOpts: string | GenerateProjectOptions,
  ratio: "9:16" | "16:9" | "1:1" = "9:16"
) {
  const payload: GenerateProjectOptions =
    typeof topicOrOpts === "string"
      ? {
          topic: topicOrOpts,
          ratio,
          video_style: "fintech",
          depth_mode: "deep",
          brand_name: "TKH CAPITAL",
          auto_render: true,
        }
      : {
          ratio: "9:16",
          video_style: "fintech",
          depth_mode: "deep",
          brand_name: "TKH CAPITAL",
          auto_render: true,
          ...topicOrOpts,
        };

  const res = await fetch(`${API_BASE_URL}/api/v1/projects/generate`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const errText = await res.text().catch(() => res.statusText);
    throw new Error(`Failed to initiate project generation: ${errText}`);
  }
  return (await res.json()) as { project_id: string; status: string };
}

export async function getProjectPreview(projectId: string): Promise<ProjectData> {
  const res = await fetch(`${API_BASE_URL}/api/v1/projects/${projectId}/preview`, {
    cache: "no-store",
  });
  if (!res.ok) {
    throw new Error(`Failed to load project preview: ${res.statusText}`);
  }
  return await res.json();
}

export async function updateScene(
  sceneId: string,
  payload: {
    narrative_text?: string;
    visual_prompt?: string;
    slide_data?: SlideDataSpec;
    regenerate_image?: boolean;
    regenerate_voice?: boolean;
  }
): Promise<SceneData> {
  const res = await fetch(`${API_BASE_URL}/api/v1/scenes/${sceneId}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    throw new Error(`Failed to update scene: ${res.statusText}`);
  }
  return await res.json();
}

export async function triggerRender(projectId: string) {
  const res = await fetch(`${API_BASE_URL}/api/v1/projects/${projectId}/render`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
  });
  if (!res.ok) {
    throw new Error(`Failed to trigger render: ${res.statusText}`);
  }
  return (await res.json()) as { task_id: string; render_job_id: string; status: string };
}

export function subscribeRenderStatus(
  projectId: string,
  onProgress: (payload: RenderStatusPayload) => void,
  onComplete: (videoUrl: string) => void,
  onError: (err: any) => void
): () => void {
  const url = `${API_BASE_URL}/api/v1/projects/${projectId}/render-status`;
  const eventSource = new EventSource(url);

  eventSource.addEventListener("progress", (event) => {
    try {
      const data: RenderStatusPayload = JSON.parse(event.data);
      onProgress(data);
      if (data.status === "COMPLETED" && data.output_video_url) {
        onComplete(data.output_video_url);
        eventSource.close();
      } else if (data.status === "FAILED") {
        onError(data.error_message || "Render failed");
        eventSource.close();
      }
    } catch (err) {
      onError(err);
    }
  });

  eventSource.onerror = (err) => {
    console.error("SSE stream error:", err);
    onError(err);
    eventSource.close();
  };

  return () => {
    eventSource.close();
  };
}

export interface TikTokStatus {
  configured: boolean;
  connected: boolean;
  open_id?: string | null;
}

export async function getTikTokStatus(): Promise<TikTokStatus> {
  const res = await fetch(`${API_BASE_URL}/api/v1/tiktok/status`, { cache: "no-store" });
  if (!res.ok) return { configured: false, connected: false };
  return await res.json();
}

export async function getTikTokAuthUrl(): Promise<string> {
  const res = await fetch(`${API_BASE_URL}/api/v1/tiktok/auth-url`, { cache: "no-store" });
  const data = await res.json();
  if (!res.ok) throw new Error(data.detail || "Không lấy được link kết nối TikTok");
  return data.auth_url;
}

export async function disconnectTikTok(): Promise<void> {
  await fetch(`${API_BASE_URL}/api/v1/tiktok/disconnect`, { method: "POST" });
}

export async function publishToTikTok(
  projectId: string,
  mode: "inbox" | "publish" = "inbox",
  privacyLevel: "SELF_ONLY" | "PUBLIC_TO_EVERYONE" = "SELF_ONLY",
  caption?: string
): Promise<{ status: string; mode: string; publish_id?: string; message: string }> {
  const res = await fetch(`${API_BASE_URL}/api/v1/tiktok/publish/${projectId}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ mode, privacy_level: privacyLevel, caption }),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.detail || "Đăng video lên TikTok thất bại");
  return data;
}

export interface OmnichannelStatus {
  composio_configured: boolean;
  tiktok: { configured: boolean; connected: boolean; account_id?: string | null };
  youtube: { configured: boolean; connected: boolean; channel_hint?: string | null };
  instagram: { configured: boolean; connected: boolean; ig_user_id?: string | null; public_url_ready?: boolean };
  facebook?: { configured: boolean; connected: boolean; page_id?: string | null };
  webhook?: { configured: boolean; connected: boolean; webhook_url?: string | null; recent_deliveries?: number };
  recent_publishes: Array<{
    project_id: string;
    title: string;
    timestamp: number;
    platforms: string[];
    results: Record<string, any>;
  }>;
}

export interface MonetizationPack {
  project_id: string;
  affiliate_url: string;
  storefront_url: string;
  cta_keyword: string;
  viral_hooks_3s: string[];
  platforms: {
    tiktok: { caption: string; pinned_comment: string };
    youtube: { title: string; description: string; pinned_comment: string };
    instagram: { caption: string; first_comment: string };
    facebook?: { caption: string; first_comment: string };
  };
  comment_auto_replies: string[];
  prime_posting_hours_vn: Array<{ slot: string; reason: string }>;
}

export interface AutoPilotCampaignItem {
  item_id: string;
  topic: string;
  slot: string;
  status: "QUEUED" | "RENDERING" | "COMPLETED" | "FAILED";
  project_id?: string | null;
  video_url?: string | null;
  publish_results?: Record<string, any>;
  error?: string | null;
}

export interface AutoPilotCampaign {
  campaign_id: string;
  created_at: number;
  video_style: VideoStyleMode;
  depth_mode: "deep" | "quick";
  brand_name: string;
  platforms: string[];
  status: "QUEUED" | "RUNNING" | "COMPLETED";
  completed_count: number;
  total_count: number;
  items: AutoPilotCampaignItem[];
}

export async function getOmnichannelStatus(): Promise<OmnichannelStatus | null> {
  const res = await fetch(`${API_BASE_URL}/api/v1/omnichannel/status`, { cache: "no-store" });
  if (!res.ok) return null;
  return await res.json();
}

export async function getYouTubeAuthUrl(): Promise<string> {
  const res = await fetch(`${API_BASE_URL}/api/v1/omnichannel/youtube/auth-url`, { cache: "no-store" });
  const data = await res.json();
  if (!res.ok) throw new Error(data.detail || "Chưa cấu hình YOUTUBE_CLIENT_ID trong .env");
  return data.auth_url;
}

export async function connectInstagramCredentials(igUserId: string, accessToken: string) {
  const res = await fetch(`${API_BASE_URL}/api/v1/omnichannel/instagram/connect`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ig_user_id: igUserId, access_token: accessToken }),
  });
  if (!res.ok) throw new Error("Lưu cấu hình Instagram thất bại");
  return await res.json();
}

export async function connectFacebookCredentials(pageId: string, accessToken: string) {
  const res = await fetch(`${API_BASE_URL}/api/v1/omnichannel/facebook/connect`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ page_id: pageId, access_token: accessToken }),
  });
  if (!res.ok) throw new Error("Lưu cấu hình Facebook Page thất bại");
  return await res.json();
}

export async function connectWebhookConfig(webhookUrl: string, secretToken: string = "") {
  const res = await fetch(`${API_BASE_URL}/api/v1/omnichannel/webhook/connect`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ webhook_url: webhookUrl, secret_token: secretToken }),
  });
  if (!res.ok) throw new Error("Lưu cấu hình Webhook thất bại");
  return await res.json();
}

export async function suggestAutoPilotTopics(videoStyle: VideoStyleMode, count: number = 4): Promise<string[]> {
  const res = await fetch(`${API_BASE_URL}/api/v1/omnichannel/autopilot/suggest-topics`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ video_style: videoStyle, count }),
  });
  if (!res.ok) return [];
  const data = await res.json();
  return data.topics || [];
}

export async function getAutoPilotCampaigns(): Promise<AutoPilotCampaign[]> {
  const res = await fetch(`${API_BASE_URL}/api/v1/omnichannel/autopilot/campaigns`, { cache: "no-store" });
  if (!res.ok) return [];
  const data = await res.json();
  return data.campaigns || [];
}

export interface ViralCNStoryItem {
  id: string;
  source_badge: string;
  blueprint: string;
  recommended_style: VideoStyleMode;
  title?: string;
  vn_title?: string;
  cn_title?: string;
  hook_3s: string;
  concrete_prop?: string;
  twist_summary?: string;
  golden_quote?: string;
  topic_prompt: string;
  url?: string;
}

export interface ViralCNSourcesResponse {
  fetched_at: number;
  live_count: number;
  live_trends: ViralCNStoryItem[];
  vault_stories: ViralCNStoryItem[];
  blueprints: Record<string, { label: string; cn_origin: string; structure: string }>;
}

export async function getChineseViralSources(refresh: boolean = false): Promise<ViralCNSourcesResponse | null> {
  const res = await fetch(
    `${API_BASE_URL}/api/v1/omnichannel/viral-sources/cn?refresh=${refresh ? "true" : "false"}`,
    { cache: "no-store" }
  );
  if (!res.ok) return null;
  return await res.json();
}

export async function adaptExternalStory(sourceInput: string): Promise<Record<string, any>> {
  const res = await fetch(`${API_BASE_URL}/api/v1/omnichannel/viral-sources/adapt`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ source_input: sourceInput }),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.detail || "Chuyển thể nội dung thất bại");
  return data;
}

export interface ImageRouterProviderStatus {
  provider: string;
  configured: boolean;
  state: "ready" | "quota_cooldown" | "circuit_open" | "unconfigured";
  cooldown_until_ict?: string | null;
  consecutive_failures: number;
  last_error?: string | null;
}

export interface ApprovalRecord {
  project_id: string;
  title: string;
  video_style: string;
  video_url: string;
  approval_status: "PENDING_APPROVAL" | "APPROVED" | "PUBLISHED" | "REJECTED" | "RERENDERING";
  platforms: string[];
  hook_text?: string;
  twist_text?: string;
  golden_quote_text?: string;
  tech_specs?: { resolution?: string; fps?: number; duration?: number; size_mb?: number; target_lufs?: number };
  platform_metadata?: Record<string, { title?: string; caption?: string; description?: string; hashtags?: string[] }>;
  telegram_sent?: boolean;
  telegram_delivery_note?: string;
  publish_results?: Record<string, any>;
  updated_at?: number;
}

export interface ApprovalQueueResponse {
  telegram: { configured: boolean; bot_token_set: boolean; chat_id?: string | null; auto_publish_without_approval: boolean };
  image_router: { priority_chain: string[]; providers: ImageRouterProviderStatus[] };
  approvals: ApprovalRecord[];
}

export async function getApprovalQueue(): Promise<ApprovalQueueResponse | null> {
  const res = await fetch(`${API_BASE_URL}/api/v1/omnichannel/approvals`, { cache: "no-store" });
  if (!res.ok) return null;
  return await res.json();
}

export async function saveTelegramConfig(botToken: string, chatId: string) {
  const res = await fetch(`${API_BASE_URL}/api/v1/omnichannel/telegram/config`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ bot_token: botToken, chat_id: chatId }),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.detail || "Lưu cấu hình Telegram thất bại");
  return data;
}

export async function executeApprovalAction(
  projectId: string,
  action: "approve" | "rerender" | "reject",
  platforms?: string[]
): Promise<ApprovalRecord> {
  const res = await fetch(`${API_BASE_URL}/api/v1/omnichannel/approvals/${projectId}/action`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ action, platforms }),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.detail || "Thao tác duyệt thất bại");
  return data;
}

export async function createAutoPilotCampaign(payload: {
  topics: string[];
  video_style: VideoStyleMode;
  depth_mode?: "deep" | "quick";
  brand_name?: string;
  platforms: string[];
  affiliate_url?: string;
  storefront_url?: string;
}): Promise<AutoPilotCampaign> {
  const res = await fetch(`${API_BASE_URL}/api/v1/omnichannel/autopilot/campaigns`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.detail || "Không tạo được chiến dịch AutoPilot");
  return data;
}

export async function getMonetizationKit(projectId: string): Promise<MonetizationPack | null> {
  const res = await fetch(`${API_BASE_URL}/api/v1/omnichannel/monetization/${projectId}`, { cache: "no-store" });
  if (!res.ok) return null;
  return await res.json();
}

export async function publishOmnichannel(
  projectId: string,
  payload: {
    platforms: string[];
    tiktok_mode?: "inbox" | "publish";
    youtube_privacy?: "private" | "unlisted" | "public";
    affiliate_url?: string;
    storefront_url?: string;
    cta_keyword?: string;
  }
) {
  const res = await fetch(`${API_BASE_URL}/api/v1/omnichannel/publish/${projectId}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.detail || "Đăng đa kênh thất bại");
  return data as { project_id: string; results: Record<string, any>; monetization_pack: MonetizationPack };
}
