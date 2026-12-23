<script setup lang="ts">
    import type { CourseCall } from "../features/map/course";
    import type { Turn } from "./useTutorChat";
    import TutorExcerpt from "./TutorExcerpt.vue";
    defineProps<{ sources: Turn["references"]; allowed: boolean; call: CourseCall; knowledgeId: string }>();
</script>
<template>
    <details>
        <summary>参考资料 · {{ sources.length }} 条</summary>
        <div v-for="(source, k) in sources" :key="source.reference_id || k" class="source">
            <div>
                [{{ k + 1 }}] 《{{ source.title }}》<span v-if="source.location"> · {{ source.location }}</span>
            </div>
            <TutorExcerpt
                v-if="allowed && source.reference_id"
                :call="call"
                :knowledge-id="knowledgeId"
                :reference-id="source.reference_id"
            />
            <small v-else-if="source.reference_id">勾选个人资料授权后可查看原文</small>
        </div>
    </details>
</template>
<style scoped>
    .source {
        margin-top: 8px;
        border-left: 2px solid #97bba9;
        padding-left: 10px;
        font-size: 14px;
        color: #294f44;
    }
    .source small {
        font-size: 13px;
    }
    summary {
        font-weight: 600;
    }
</style>
