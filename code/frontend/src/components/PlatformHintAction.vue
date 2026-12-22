<script setup lang="ts">
    import { Lightbulb } from "lucide-vue-next";
    import { NButton } from "naive-ui";
    import type { HintControl } from "./platformHint";
    defineProps<{ hint: HintControl; pending: boolean }>();
</script>
<template>
    <div class="platform-hint">
        <NButton
            type="primary"
            secondary
            round
            size="small"
            :loading="hint.loading"
            :disabled="hint.disabled || pending"
            @click="hint.request"
        >
            <template #icon><Lightbulb :size="16" /></template>
            {{ hint.loading ? "获取中…" : hint.error ? "重试本题提示" : "获取本题提示" }}
        </NButton>
        <span>{{
            hint.round.startsWith("task:") ? "获取后，本题不计入独立答对" : "提示后答对，学习分析权重降低"
        }}</span>
        <span v-if="hint.error" role="alert">{{ hint.error }}</span>
    </div>
</template>
<style scoped>
    .platform-hint {
        display: flex;
        align-items: center;
        flex-wrap: wrap;
        gap: 6px 10px;
        color: #536d65;
        font-size: 13px;
        padding-bottom: 12px;
        margin-bottom: 12px;
        border-bottom: 1px solid #dde6de;
    }
    .platform-hint [role="alert"] {
        width: 100%;
        color: #984700;
    }
</style>
