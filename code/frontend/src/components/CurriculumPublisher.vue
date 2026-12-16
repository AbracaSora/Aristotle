<script setup lang="ts">
    import { computed, ref } from "vue";
    import { NAlert, NButton, NCheckbox, NInput } from "naive-ui";
    import type { CourseCall } from "../features/map/course";

    const props = defineProps<{ call: CourseCall }>();
    const draft = ref("");
    const confirmed = ref(false);
    const busy = ref(false);
    const error = ref("");
    const published = ref("");
    const preview = computed(() => {
        try {
            const data = JSON.parse(draft.value);
            if (!data || typeof data.graph_version !== "string") return null;
            if (![data.subjects, data.chapters, data.knowledge_points, data.questions].every(Array.isArray))
                return null;
            return data;
        } catch {
            return null;
        }
    });

    function edit(text: string) {
        draft.value = text;
        confirmed.value = false;
        error.value = "";
        published.value = "";
    }

    async function publish() {
        if (!preview.value || !confirmed.value || busy.value) return;
        busy.value = true;
        error.value = "";
        try {
            const receipt = await props.call<{ graph_version: string; knowledge_points: number }>(
                "/admin/curriculum",
                "POST",
                preview.value,
            );
            published.value = `已发布 ${receipt.graph_version}，共 ${receipt.knowledge_points} 个知识点。`;
            confirmed.value = false;
        } catch (e) {
            error.value = e instanceof Error ? e.message : "课程发布失败";
        } finally {
            busy.value = false;
        }
    }
</script>
<template>
    <section class="panel" aria-label="发布 408 课程">
        <h2>发布 408 课程</h2>
        <p>粘贴完整发布包，包含版本、科目、章节、知识点及其先修和预设题集合，以及已审核的标准题版本。</p>
        <NInput
            aria-label="课程发布包 JSON"
            type="textarea"
            :rows="7"
            :value="draft"
            :disabled="busy"
            @update:value="edit"
        />
        <p v-if="draft && !preview">
            请检查 JSON 格式以及 graph_version、subjects、chapters、knowledge_points、questions 字段。
        </p>
        <template v-if="preview">
            <p>
                {{ preview.graph_version }} · {{ preview.subjects.length }} 科 · {{ preview.chapters.length }} 章 ·
                {{ preview.knowledge_points.length }} 个知识点 · {{ preview.questions.length }} 个题目版本
            </p>
            <NCheckbox v-model:checked="confirmed" :disabled="busy">已核对完整范围，包中省略的原知识点将停用</NCheckbox>
        </template>
        <NButton type="primary" :loading="busy" :disabled="!confirmed || !preview || busy" @click="publish"
            >发布课程版本</NButton
        >
        <NAlert v-if="error" role="alert" type="error">{{ error }}</NAlert>
        <p v-if="published" role="status">{{ published }}</p>
    </section>
</template>
