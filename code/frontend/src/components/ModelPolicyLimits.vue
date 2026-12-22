<script lang="ts">
    export interface PolicyLimit {
        timeout_field: string;
        budget_field: string;
        max_timeout: number;
        max_budget: number;
        timeout_seconds: number;
        total_budget_seconds: number;
    }
    export type PolicyLimits = Record<string, PolicyLimit>;
</script>
<script setup lang="ts">
    import { NButton, NInputNumber } from "naive-ui";
    import { computed } from "vue";
    const settings = defineModel<Record<string, number | null>>({ required: true });
    const props = defineProps<{ limits: PolicyLimits; disabled: boolean }>();
    const names: Record<string, string> = {
        long_generation: "长任务 · 学习报告、小测、加练与变式",
        agent: "辅导助手 · 对话与工具调用",
        embedding: "向量服务 · 索引与检索",
    };
    const extra = computed(() => Object.entries(props.limits).filter(([key]) => key !== "interactive"));
    function reset(policy: PolicyLimit) {
        settings.value = { ...settings.value, [policy.timeout_field]: null, [policy.budget_field]: null };
    }
</script>
<template>
    <div v-for="[key, policy] in extra" :key="key" :data-testid="'limits-' + key" class="policy">
        <div class="policy-title">
            <strong>{{ names[key] || key }}</strong>
            <NButton size="small" :disabled="disabled" @click="reset(policy)">
                {{ key === "long_generation" ? "恢复默认" : "跟随普通交互" }}
            </NButton>
        </div>
        <div class="settings-grid">
            <label
                >单次超时（秒）
                <NInputNumber
                    v-model:value="settings[policy.timeout_field]"
                    :disabled="disabled"
                    :min="1"
                    :max="policy.max_timeout"
                    :placeholder="key === 'long_generation' ? '服务端默认' : '跟随普通交互'"
                />
            </label>
            <label
                >任务总时限（秒）
                <NInputNumber
                    v-model:value="settings[policy.budget_field]"
                    :disabled="disabled"
                    :min="1"
                    :max="policy.max_budget"
                    :placeholder="key === 'long_generation' ? '服务端默认' : '跟随普通交互'"
                />
            </label>
        </div>
        <span class="muted"
            >已保存的时限为单次 {{ policy.timeout_seconds }} 秒，合计 {{ policy.total_budget_seconds }} 秒。</span
        >
    </div>
</template>
<style scoped>
    .policy {
        border-top: 1px solid #dbe5df;
        padding-block: 1rem;
    }
    .policy-title {
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        justify-content: space-between;
        gap: 0.5rem;
    }
    .policy .settings-grid {
        margin: 0.7rem 0;
    }
</style>
