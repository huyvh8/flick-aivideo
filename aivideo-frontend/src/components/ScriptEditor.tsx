"use client";

import React, { useState } from "react";
import { SceneData } from "@/lib/api";
import { Edit3, Hash, Save, Volume2, Sparkles, Check, RefreshCw } from "lucide-react";

interface ScriptEditorProps {
  seoTitle: string;
  setSeoTitle: (val: string) => void;
  seoDescription: string;
  setSeoDescription: (val: string) => void;
  hashtags: string[];
  setHashtags: (val: string[]) => void;
  scenes: SceneData[];
  onUpdateSceneText: (sceneId: string, newText: string, regenVoice: boolean) => Promise<void>;
  updatingSceneId: string | null;
}

export function ScriptEditor({
  seoTitle,
  setSeoTitle,
  seoDescription,
  setSeoDescription,
  hashtags,
  setHashtags,
  scenes,
  onUpdateSceneText,
  updatingSceneId,
}: ScriptEditorProps) {
  const [newTagInput, setNewTagInput] = useState("");
  const [editedScenes, setEditedScenes] = useState<{ [id: string]: string }>({});

  const handleTagAdd = (e: React.KeyboardEvent) => {
    if (e.key === "Enter" && newTagInput.trim()) {
      e.preventDefault();
      const cleanTag = newTagInput.startsWith("#") ? newTagInput.trim() : `#${newTagInput.trim()}`;
      if (!hashtags.includes(cleanTag)) {
        setHashtags([...hashtags, cleanTag]);
      }
      setNewTagInput("");
    }
  };

  const removeTag = (tagToRemove: string) => {
    setHashtags(hashtags.filter((t) => t !== tagToRemove));
  };

  const handleSceneTextChange = (sceneId: string, text: string) => {
    setEditedScenes((prev) => ({ ...prev, [sceneId]: text }));
  };

  return (
    <div className="flex flex-col gap-6 p-5 bg-slate-900/50 border border-slate-800/80 rounded-2xl h-full overflow-y-auto">
      {/* Section Header */}
      <div className="border-b border-slate-800 pb-3 flex items-center justify-between">
        <div>
          <h2 className="text-sm font-bold text-white uppercase tracking-wider flex items-center gap-2">
            <Edit3 className="w-4 h-4 text-indigo-400" />
            Script & Metadata Editor
          </h2>
          <p className="text-xs text-slate-400">Chỉnh sửa kịch bản, lời thoại & thông tin tối ưu SEO</p>
        </div>
        <span className="text-xs text-slate-500 font-mono">{scenes.length} Scenes</span>
      </div>

      {/* SEO Title Input */}
      <div className="flex flex-col gap-1.5">
        <div className="flex justify-between items-center text-xs">
          <label className="font-semibold text-slate-300">Tiêu đề SEO (Click-worthy Title):</label>
          <span className="text-slate-500 text-[11px]">{seoTitle.length}/100 chars</span>
        </div>
        <input
          type="text"
          value={seoTitle}
          onChange={(e) => setSeoTitle(e.target.value)}
          className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3.5 py-2 text-xs text-slate-100 focus:outline-none focus:border-indigo-500 transition-colors"
        />
      </div>

      {/* SEO Description Input */}
      <div className="flex flex-col gap-1.5">
        <label className="font-semibold text-xs text-slate-300">Mô tả Video (Description):</label>
        <textarea
          rows={3}
          value={seoDescription}
          onChange={(e) => setSeoDescription(e.target.value)}
          className="w-full bg-slate-950 border border-slate-800 rounded-lg p-3 text-xs text-slate-200 focus:outline-none focus:border-indigo-500 transition-colors resize-none leading-relaxed"
        />
      </div>

      {/* Hashtags Section */}
      <div className="flex flex-col gap-2">
        <label className="font-semibold text-xs text-slate-300 flex items-center gap-1.5">
          <Hash className="w-3.5 h-3.5 text-purple-400" /> Hashtags Gợi ý:
        </label>
        <div className="flex flex-wrap gap-1.5 items-center bg-slate-950 border border-slate-800 p-2.5 rounded-lg min-h-[42px]">
          {hashtags.map((tag) => (
            <span
              key={tag}
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md text-[11px] font-medium bg-purple-950/60 text-purple-300 border border-purple-800/40"
            >
              {tag}
              <button
                type="button"
                onClick={() => removeTag(tag)}
                className="hover:text-red-400 ml-0.5"
              >
                ×
              </button>
            </span>
          ))}
          <input
            type="text"
            placeholder="+ Nhập tag & gõ Enter..."
            value={newTagInput}
            onChange={(e) => setNewTagInput(e.target.value)}
            onKeyDown={handleTagAdd}
            className="bg-transparent text-xs text-slate-200 placeholder-slate-600 focus:outline-none min-w-[130px] flex-1 px-1"
          />
        </div>
      </div>

      {/* Scene Narratives Editor List */}
      <div className="flex flex-col gap-3 pt-2">
        <label className="font-semibold text-xs text-slate-300">
          Kịch bản Phân cảnh (Scene Narratives):
        </label>

        {scenes.map((scene) => {
          const currentText = editedScenes[scene.id] !== undefined ? editedScenes[scene.id] : scene.narrative_text;
          const isModified = editedScenes[scene.id] !== undefined && editedScenes[scene.id] !== scene.narrative_text;
          const isUpdating = updatingSceneId === scene.id;

          return (
            <div
              key={scene.id}
              className="p-3.5 rounded-xl border border-slate-800 bg-slate-950/70 hover:border-slate-700 transition-all flex flex-col gap-2.5"
            >
              <div className="flex justify-between items-center text-xs">
                <span className="font-bold text-indigo-400 flex items-center gap-1.5">
                  <span className="w-5 h-5 rounded-full bg-indigo-950 border border-indigo-800 text-[11px] flex items-center justify-center text-indigo-300">
                    {scene.scene_order}
                  </span>
                  Phân cảnh #{scene.scene_order}
                </span>
                <span className="text-[11px] text-slate-500 font-mono">
                  ~{scene.duration_seconds.toFixed(1)}s
                </span>
              </div>

              <textarea
                rows={2}
                value={currentText}
                onChange={(e) => handleSceneTextChange(scene.id, e.target.value)}
                className="w-full bg-slate-900 border border-slate-800/90 rounded-lg p-2.5 text-xs text-slate-100 focus:outline-none focus:border-indigo-500 transition-colors leading-relaxed resize-none"
              />

              <div className="flex justify-between items-center">
                <span className="text-[10px] text-slate-500">
                  {currentText.split(/\s+/).filter(Boolean).length} từ (words)
                </span>

                <button
                  onClick={() => onUpdateSceneText(scene.id, currentText, true)}
                  disabled={isUpdating}
                  className={`px-3 py-1.5 rounded-lg text-xs font-medium flex items-center gap-1.5 transition-all ${
                    isModified
                      ? "bg-indigo-600 hover:bg-indigo-500 text-white shadow-md shadow-indigo-600/30"
                      : "bg-slate-900 hover:bg-slate-800 text-slate-400 border border-slate-800"
                  }`}
                >
                  {isUpdating ? (
                    <>
                      <RefreshCw className="w-3 h-3 animate-spin text-indigo-300" />
                      <span>Updating...</span>
                    </>
                  ) : (
                    <>
                      <Volume2 className="w-3 h-3 text-purple-400" />
                      <span>{isModified ? "Lưu & Regen Voice" : "Regen Voice"}</span>
                    </>
                  )}
                </button>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
