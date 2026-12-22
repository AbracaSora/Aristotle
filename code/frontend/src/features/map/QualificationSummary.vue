<script setup lang="ts">
    import { computed } from "vue";
    import { GitBranch, ClipboardCheck, Award } from "lucide-vue-next";
    import type { QualificationDetail } from "./qualification";

    const props = defineProps<{ detail: QualificationDetail; taskId: string }>();
    const mastered = computed(
        () => props.detail.mastery_status === "mastered" || !!props.detail.ai_test.passed_test_id,
    );
    const prerequisite = computed(() => {
        const d = props.detail;
        if (mastered.value) return "已通过最终小测";
        if (d.prerequisite_qualified && !d.qualification_papers.some((p) => p.task_id === props.taskId))
            return "此前已达标，本轮成绩不影响资格";
        return "本卷独立答对 " + d.independent_correct_count + " 题，需达到 " + d.required_correct_count + " 题";
    });
    const testHint = computed(() => {
        const d = props.detail;
        if (mastered.value) return "已通过，无需再次参加";
        if (d.ai_test.eligible) return "已获得参加最终小测的资格";
        const count = d.correction_question_keys.length;
        return count ? "回看试卷，完成剩余 " + count + " 道错题的变式订正" : "普通卷全对或完成该卷全部错题订正";
    });
</script>
<template>
    <section class="qualifications" aria-label="学习资格">
        <div>
            <GitBranch :size="18" /><strong>先修要求</strong>
            <span :class="{ met: detail.prerequisite_qualified }">{{
                detail.prerequisite_qualified ? "已满足" : "待达标"
            }}</span>
            <p>{{ prerequisite }}</p>
        </div>
        <div>
            <ClipboardCheck :size="18" /><strong>小测资格</strong>
            <span :class="{ met: mastered || detail.ai_test.eligible }">{{
                mastered ? "已通过" : detail.ai_test.eligible ? "可参加" : "待解锁"
            }}</span>
            <p>{{ testHint }}</p>
        </div>
        <div>
            <Award :size="18" /><strong>知识点掌握</strong>
            <span :class="{ met: mastered }">{{ mastered ? "已掌握" : "未掌握" }}</span>
            <p>{{ mastered ? "已达成掌握要求，复习不影响记录" : "在同一份最终小测中全部答对" }}</p>
        </div>
    </section>
</template>
<style scoped>
    .qualifications {
        width: 100%;
        margin: 10px 0 22px;
        border-top: 1px solid var(--edge);
        padding-top: 12px;
    }
    .qualifications div {
        display: grid;
        align-items: center;
        grid-template-columns: 20px 90px 68px 1fr;
        gap: 10px;
        padding: 8px 0;
        text-align: left;
    }
    svg {
        color: var(--pine);
    }
    span {
        justify-self: start;
        border-radius: 6px;
        padding: 2px 8px;
        background: #f1f3f0;
        color: var(--quiet);
        font-size: 13px;
    }
    .met {
        background: var(--mist);
        color: var(--pine);
    }
    p {
        color: var(--quiet);
        font-size: 14px;
    }
    @media (max-width: 700px) {
        .qualifications div {
            grid-template-columns: 20px 1fr auto;
        }
        p {
            grid-column: 2/-1;
        }
    }
</style>
