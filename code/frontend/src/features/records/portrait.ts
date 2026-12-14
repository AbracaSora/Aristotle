import type { CourseCall } from "../map/course";

export interface PortraitMetric {
  id: string; label: string; total: number; correct: number; accuracy: number | null;
  kind?: string; subject_id?: string;
}
export interface LearningPortraitSnapshot {
  id: string; generated_at: string;
  window: {kind: "all_history"; started_at: string; ended_at: string; attempt_count: number; question_count: number};
  statistics: {total: number; correct: number; accuracy: number; question_count: number;
    dimensions: PortraitMetric[]; subjects: PortraitMetric[]; chapters: PortraitMetric[]};
  preferences: string[]; strengths: PortraitMetric[]; needs_practice: PortraitMetric[]; limitations: string[];
  next_step: string;
}
export type PortraitResponse = {portrait: LearningPortraitSnapshot | null};
export function readPortrait(call: CourseCall) {
  return call<PortraitResponse>("/me/learning-portrait");
}
export function generatePortrait(call: CourseCall, requestId: string) {
  return call<PortraitResponse>("/me/learning-portrait", "POST", {request_id: requestId});
}
