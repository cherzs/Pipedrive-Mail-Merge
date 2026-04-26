import { Color } from "@tiptap/extension-color";
import Link from "@tiptap/extension-link";
import Placeholder from "@tiptap/extension-placeholder";
import TextStyle from "@tiptap/extension-text-style";
import Underline from "@tiptap/extension-underline";
import { EditorContent, useEditor } from "@tiptap/react";
import StarterKit from "@tiptap/starter-kit";
import CharacterCount from "@tiptap/extension-character-count";
import { forwardRef, useImperativeHandle, useMemo, useState } from "react";
import { createPortal } from "react-dom";

import PipedriveTag from "../extensions/PipedriveTag";
import TagPicker, { type TagOption } from "./TagPicker";

type TemplateEditorProps = {
  subject: string;
  initialHtml: string;
  previewPayload: Record<string, string>;
  onSubjectChange: (value: string) => void;
  onChange: (value: { html: string; text: string }) => void;
};

export type TemplateEditorRef = {
  getHTML: () => string;
  getText: () => string;
};

const COLORS = ["#0f172a", "#1d4ed8", "#059669", "#b45309", "#be123c"];

function replaceTags(template: string, payload: Record<string, string>): string {
  return template.replace(/{{\s*([\w.]+)\s*}}/g, (_, key: string) => payload[key] || "");
}

function normalizeExportedHtml(rawHtml: string): string {
  return rawHtml.replace(
    /<span[^>]*data-pipedrive-tag="true"[^>]*>\s*{{\s*([\w.]+)\s*}}\s*<\/span>/gi,
    "{{$1}}"
  );
}

function LinkDialog({
  linkInputValue,
  onChange,
  onCancel,
  onApply
}: {
  linkInputValue: string;
  onChange: (value: string) => void;
  onCancel: () => void;
  onApply: () => void;
}) {
  return (
    <div className="fixed inset-0 z-[9999] flex items-center justify-center bg-slate-900/40 p-4">
      <div className="w-full max-w-md rounded-xl bg-white p-4 shadow-xl">
        <h3 className="text-sm font-semibold text-slate-900">Insert URL</h3>
        <input
          value={linkInputValue}
          onChange={(event) => onChange(event.target.value)}
          className="mt-3 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-brand-500 focus:outline-none"
          placeholder="https://"
          autoFocus
        />
        <div className="mt-4 flex justify-end gap-2">
          <button
            type="button"
            onClick={onCancel}
            className="rounded-lg border border-slate-300 px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            Cancel
          </button>
          <button
            type="button"
            onClick={onApply}
            className="rounded-lg bg-brand-600 px-3 py-2 text-xs font-semibold text-white hover:bg-brand-700"
          >
            Apply
          </button>
        </div>
      </div>
    </div>
  );
}

const TemplateEditor = forwardRef<TemplateEditorRef, TemplateEditorProps>(function TemplateEditor(
  { subject, initialHtml, previewPayload, onSubjectChange, onChange },
  ref
) {
  const [previewMode, setPreviewMode] = useState(false);
  const [isLinkDialogOpen, setIsLinkDialogOpen] = useState(false);
  const [linkInputValue, setLinkInputValue] = useState("https://");

  const editor = useEditor({
    extensions: [
      StarterKit,
      Underline,
      Link.configure({
        openOnClick: false,
        autolink: true,
        protocols: ["http", "https", "mailto"]
      }),
      TextStyle,
      Color,
      Placeholder.configure({
        placeholder: "Write your personalized message here..."
      }),
      CharacterCount,
      PipedriveTag
    ],
    content: initialHtml,
    onUpdate: ({ editor: nextEditor }) => {
      onChange({
        html: normalizeExportedHtml(nextEditor.getHTML()),
        text: nextEditor.getText()
      });
    }
  });

  useImperativeHandle(
    ref,
    () => ({
      getHTML: () => normalizeExportedHtml(editor?.getHTML() || ""),
      getText: () => editor?.getText() || ""
    }),
    [editor]
  );

  const previewSubject = useMemo(() => replaceTags(subject, previewPayload), [previewPayload, subject]);
  const previewBody = useMemo(() => replaceTags(normalizeExportedHtml(editor?.getHTML() || initialHtml), previewPayload), [editor, initialHtml, previewPayload]);

  const charCount = editor?.storage.characterCount.characters() || 0;

  const insertTag = (tag: TagOption) => {
    editor?.chain().focus().insertPipedriveTag(tag).run();
  };

  const setLink = () => {
    if (!editor) {
      return;
    }
    const previous = editor.getAttributes("link").href as string | undefined;
    setLinkInputValue(previous || "https://");
    setIsLinkDialogOpen(true);
  };

  const closeLinkDialog = () => {
    setIsLinkDialogOpen(false);
    setLinkInputValue("https://");
  };

  const submitLink = () => {
    if (!editor) {
      return;
    }
    const nextUrl = linkInputValue.trim();
    if (!nextUrl) {
      editor.chain().focus().unsetLink().run();
      closeLinkDialog();
      return;
    }
    editor.chain().focus().setLink({ href: nextUrl }).run();
    closeLinkDialog();
  };

  return (
    <section className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-soft">
      <label className="block space-y-2">
        <span className="text-sm font-medium text-slate-700">Subject</span>
        <input
          value={subject}
          onChange={(event) => onSubjectChange(event.target.value)}
          className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm focus:border-brand-500 focus:outline-none"
          placeholder="Hi {{first_name}}, quick follow up"
        />
      </label>

      <div className="flex flex-wrap items-center gap-2 rounded-xl border border-slate-200 bg-slate-50 p-2">
        <TagPicker onPick={insertTag} />
        <button type="button" onClick={() => editor?.chain().focus().toggleBold().run()} className="rounded-md border border-slate-300 px-2 py-1 text-xs transition-colors hover:bg-white hover:shadow-sm active:scale-95">Bold</button>
        <button type="button" onClick={() => editor?.chain().focus().toggleItalic().run()} className="rounded-md border border-slate-300 px-2 py-1 text-xs transition-colors hover:bg-white hover:shadow-sm active:scale-95">Italic</button>
        <button type="button" onClick={() => editor?.chain().focus().toggleUnderline().run()} className="rounded-md border border-slate-300 px-2 py-1 text-xs transition-colors hover:bg-white hover:shadow-sm active:scale-95">Underline</button>
        <button type="button" onClick={setLink} className="rounded-md border border-slate-300 px-2 py-1 text-xs transition-colors hover:bg-white hover:shadow-sm active:scale-95">Link</button>
        <button type="button" onClick={() => editor?.chain().focus().toggleBulletList().run()} className="rounded-md border border-slate-300 px-2 py-1 text-xs transition-colors hover:bg-white hover:shadow-sm active:scale-95">Bullet List</button>

        <div className="flex items-center gap-1">
          {COLORS.map((color) => (
            <button
              key={color}
              type="button"
              className="size-5 rounded-full border border-white shadow transition-transform hover:scale-110 hover:shadow-md active:scale-95"
              style={{ backgroundColor: color }}
              onClick={() => editor?.chain().focus().setColor(color).run()}
              aria-label={`Set color ${color}`}
            />
          ))}
        </div>

        <button
          type="button"
          onClick={() => setPreviewMode((prev) => !prev)}
          className="ml-auto rounded-md border border-slate-300 bg-white px-4 py-1.5 text-xs font-semibold text-slate-700 shadow-sm transition-all duration-200 hover:-translate-y-0.5 hover:bg-slate-50 hover:shadow active:scale-95"
        >
          {previewMode ? "Back to Edit" : "Preview"}
        </button>
      </div>

      {previewMode ? (
        <div className="rounded-xl border border-slate-200 bg-slate-50 p-4">
          <p className="mb-2 text-sm font-semibold text-slate-900">{previewSubject || "(empty subject)"}</p>
          <div className="prose prose-sm max-w-none" dangerouslySetInnerHTML={{ __html: previewBody || "<p>(empty body)</p>" }} />
        </div>
      ) : (
        <div className="relative">
          <div className="min-h-[240px] rounded-xl border border-slate-300 bg-white px-3 py-2">
            <EditorContent editor={editor} className="tiptap-editor" />
          </div>
          <p className="mt-2 text-right text-xs text-slate-500">{charCount} characters</p>
        </div>
      )}
      {isLinkDialogOpen
        ? createPortal(
          <LinkDialog
            linkInputValue={linkInputValue}
            onChange={setLinkInputValue}
            onCancel={closeLinkDialog}
            onApply={submitLink}
          />,
          document.body
        )
        : null}
    </section>
  );
});

export default TemplateEditor;
