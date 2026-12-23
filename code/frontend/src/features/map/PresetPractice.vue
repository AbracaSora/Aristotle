<script setup lang="ts">
    import { isConflict } from "../../api";
    import { onMounted, ref, shallowRef } from "vue";
    import { NAlert, NButton, NSkeleton } from "naive-ui";
    import LegacyPractice from "./LegacyPractice.vue";
    import MasteryPractice from "./MasteryPractice.vue";
    import { openPreset, type LegacyTask, type PresetTask, type CourseProgress, type CourseCall } from "./course";

    const props = defineProps<{
        account: string;
        knowledgeId: string;
        call: CourseCall;
        progress?: CourseProgress;
        unlocked?: string[];
        syncing?: boolean;
    }>();
    const emit = defineEmits<{ drill: []; changed: []; back: []; results: [visible: boolean] }>();

    const sheet = shallowRef<PresetTask>();
    const error = ref("");
    async function open() {
        sheet.value = undefined;
        error.value = "";
        try {
            sheet.value = await openPreset(props.call, props.knowledgeId);
        } catch (reason) {
            if (isConflict(reason)) emit("changed");
            error.value = (reason instanceof Error && reason.message) || "读取练习失败，请重试。";
        }
    }
    onMounted(open);
</script>
<template>
    <section class="practice-stage" aria-label="课程预设练习">
        <LegacyPractice
            :knowledge-id="knowledgeId"
            v-if="sheet?.policy_version === 'mastery-v3'"
            :initial="sheet as LegacyTask"
            :call="call"
            :syncing="syncing"
            :unlocked="unlocked"
            @changed="emit('changed')"
            @reload="open"
            @results="emit('results', $event)"
            @back="emit('back')"
        />
        <MasteryPractice
            v-else-if="sheet"
            :account="account"
            :initial="sheet"
            :progress="progress"
            :unlocked="unlocked"
            :syncing="syncing"
            :call="call"
            :knowledge-id="knowledgeId"
            @drill="emit('drill')"
            @changed="emit('changed')"
            @results="emit('results', $event)"
            @back="emit('back')"
        />
        <template v-else-if="error">
            <NAlert type="warning">{{ error }}</NAlert>
            <NButton @click="emit('back')">返回学习地图</NButton>
            <NButton @click="open">重新加载题目</NButton>
        </template>
        <div v-else role="status">
            正在读取题目…
            <NSkeleton :repeat="4" height="48px" :sharp="false" style="margin-top: 12px" />
        </div>
    </section>
</template>
