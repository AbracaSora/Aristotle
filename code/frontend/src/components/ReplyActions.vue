<script setup lang="ts">
    import { ref, onBeforeUnmount } from "vue";
    import { Copy, Pencil } from "lucide-vue-next";
    import { NButton } from "naive-ui";
    import { copyText } from "./markdown/copyText";
    const props = defineProps<{ answer: string; editable: boolean }>();
    defineEmits<{ edit: [] }>();
    const label = ref("复制回答");
    let timer: number;
    onBeforeUnmount(() => window.clearTimeout(timer));
    async function copy() {
        try {
            await copyText(props.answer);
            label.value = "已复制";
        } catch {
            label.value = "请手动复制";
        }
        window.clearTimeout(timer);
        timer = window.setTimeout(() => (label.value = "复制回答"), 1800);
    }
</script>
<template>
    <div class="actions-row">
        <NButton text size="small" @click="copy"
            ><template #icon><Copy :size="14" /></template><span aria-live="polite">{{ label }}</span></NButton
        >
        <NButton
            v-if="editable"
            text
            size="small"
            title="将上一条问题放回输入框，修改后作为新问题发送"
            @click="$emit('edit')"
            ><template #icon><Pencil :size="14" /></template>编辑问题</NButton
        >
        <slot />
    </div>
</template>
<style scoped>
    .actions-row {
        display: flex;
        align-items: center;
        flex-wrap: wrap;
        gap: 8px 16px;
        margin: 8px 2px 0;
        color: #315b4e;
    }
    .actions-row :deep(button) {
        min-height: 28px;
        color: inherit;
        font-size: 14px;
    }
</style>
