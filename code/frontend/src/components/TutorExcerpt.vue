<script setup lang="ts">
    import { onBeforeUnmount, ref } from "vue";
    import { NButton } from "naive-ui";
    import { ApiError } from "../api";
    import type { CourseCall } from "../features/map/course";

    const props = defineProps<{ call: CourseCall; knowledgeId: string; referenceId: string }>();
    const text = ref("");
    const error = ref("");
    const loading = ref(false);
    let controller: AbortController | undefined;
    function clear() {
        controller?.abort();
        text.value = error.value = "";
    }
    onBeforeUnmount(clear);
    async function toggle() {
        if (text.value) return clear();
        error.value = "";
        loading.value = true;
        controller = new AbortController();
        const signal = controller.signal;
        const path =
            "/learning-assistant/references/" +
            encodeURIComponent(props.referenceId) +
            "?knowledge_id=" +
            encodeURIComponent(props.knowledgeId);
        try {
            const result = await props.call<{ text: string }>(path, "GET", undefined, signal);
            if (!signal.aborted) text.value = result.text;
        } catch (e) {
            if (signal.aborted) return;
            error.value =
                e instanceof ApiError && e.status === 404
                    ? "引用已失效，请核对资料授权后重新提问。"
                    : "暂时无法读取原文，请重试。";
        } finally {
            loading.value = false;
        }
    }
</script>
<template>
    <NButton text type="primary" size="small" :loading="loading" :aria-expanded="!!text" @click="toggle">
        {{ text ? "收起原文" : "查看原文" }}
    </NButton>
    <p v-if="error" role="alert">{{ error }}</p>
    <blockquote v-if="text">{{ text }}</blockquote>
</template>
<style scoped>
    blockquote {
        margin: 8px 0;
        padding-left: 10px;
        border-left: 3px solid #8cb6a4;
        white-space: pre-wrap;
        overflow-wrap: anywhere;
        font-size: 14px;
    }
</style>
