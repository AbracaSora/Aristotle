import { ref, onBeforeUnmount } from "vue";
import type { CourseCall } from "./course";
export interface QualificationDetail {
    independent_correct_count: number;
    required_correct_count: number;
    prerequisite_qualified: boolean;
    qualification_papers: { task_id: string }[];
    correction_question_keys: string[];
    supplemental_question_keys: string[];
    mastery_status: string;
    ai_test: { eligible: boolean; passed_test_id: string | null };
}

export function useQualification(call: CourseCall, knowledgeId: string) {
    const detail = ref<QualificationDetail>();
    const detailFailed = ref(false);
    let revision = 0;
    async function loadDetail() {
        const current = ++revision;
        detailFailed.value = false;
        detail.value = undefined;
        try {
            const result = await call<QualificationDetail>(
                `/knowledge-points/${encodeURIComponent(knowledgeId)}/progress-detail`,
            );
            if (current === revision) detail.value = result;
        } catch {
            if (current === revision) detailFailed.value = true;
        }
    }

    function clearDetail() {
        revision++;
        detail.value = undefined;
    }
    onBeforeUnmount(clearDetail);
    return { detail, detailFailed, loadDetail, clearDetail };
}
