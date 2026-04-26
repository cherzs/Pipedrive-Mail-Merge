import { Node, mergeAttributes } from "@tiptap/core";

type TagCategory = "contact" | "deal" | "custom";

export type PipedriveTagAttrs = {
  key: string;
  label: string;
  category: TagCategory;
};

const CATEGORY_CLASS: Record<TagCategory, string> = {
  contact: "pm-tag pm-tag-contact",
  deal: "pm-tag pm-tag-deal",
  custom: "pm-tag pm-tag-custom"
};

declare module "@tiptap/core" {
  interface Commands<ReturnType> {
    pipedriveTag: {
      insertPipedriveTag: (attrs: PipedriveTagAttrs) => ReturnType;
    };
  }
}

export const PipedriveTag = Node.create({
  name: "pipedriveTag",
  group: "inline",
  inline: true,
  atom: true,
  selectable: true,

  addAttributes() {
    return {
      key: {
        default: ""
      },
      label: {
        default: ""
      },
      category: {
        default: "custom"
      }
    };
  },

  parseHTML() {
    return [{ tag: "span[data-pipedrive-tag]" }];
  },

  renderHTML({ HTMLAttributes }) {
    const category = (HTMLAttributes.category || "custom") as TagCategory;
    const label = HTMLAttributes.label || HTMLAttributes.key || "Pipedrive Field";

    return [
      "span",
      mergeAttributes(HTMLAttributes, {
        "data-pipedrive-tag": "true",
        contenteditable: "false",
        class: CATEGORY_CLASS[category],
        title: label
      }),
      `{{${HTMLAttributes.key}}}`
    ];
  },

  renderText({ node }) {
    return `{{${node.attrs.key}}}`;
  },

  addCommands() {
    return {
      insertPipedriveTag:
        (attrs: PipedriveTagAttrs) =>
        ({ chain }) => {
          return chain().insertContent({ type: this.name, attrs }).insertContent(" ").run();
        }
    };
  },

  addKeyboardShortcuts() {
    return {
      Backspace: () => {
        const { state, view } = this.editor;
        const { empty, $from } = state.selection;
        if (!empty) {
          return false;
        }

        const nodeBefore = $from.nodeBefore;
        if (!nodeBefore || nodeBefore.type.name !== this.name) {
          return false;
        }

        const from = $from.pos - nodeBefore.nodeSize;
        const to = $from.pos;
        const transaction = state.tr.delete(from, to);
        view.dispatch(transaction);
        return true;
      }
    };
  }
});

export default PipedriveTag;
