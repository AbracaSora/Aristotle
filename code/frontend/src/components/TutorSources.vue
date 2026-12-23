<script setup lang="ts">
    import type { CourseCall } from "../features/map/course";
    import type { Turn } from "./useTutorChat";
    import TutorExcerpt from "./TutorExcerpt.vue";
    defineProps<{ turn: Turn; allowed: boolean; call: CourseCall; knowledgeId: string }>();
</script>
<template>
    <details>
        <summary>
            回答依据 · {{ turn.references.length ? "参考资料 " + turn.references.length + " 条" : "未提供可核验来源" }}
        </summary>
        <div class="trace">
            {{ turn.access }}<br />
            {{ turn.queries.length ? "已查询 " + turn.queries.join(" → ") : "未返回工具查询记录" }}
            <div v-for="(mode, j) in turn.retrieval" :key="j">{{ mode }}</div>
        </div>
        <div v-for="(source, k) in turn.references" :key="source.reference_id || k" class="source">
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
    details {
        margin-top: 10px;
        font-size: 14px;
        line-height: 1.6;
        color: #46645b;
    }
    .trace {
        margin-top: 6px;
    }
    .source {
        margin-top: 8px;
        border-left: 2px solid #97bba9;
        padding-left: 10px;
        font-size: 14px;
        color: #294f44;
    }
    .source small {
        font-size: 14px;
    }
    summary {
        cursor: pointer;
        color: #165c48;
        font-weight: 600;
    }
</style>
