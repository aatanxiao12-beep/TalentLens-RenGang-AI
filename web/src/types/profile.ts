/** 简历画像（与后端 CandidateProfile 对齐，供预览用）。 */

export type ResumeDate = {
  raw: string;
  normalized?: string | null;
  is_present?: boolean;
};

export type CandidateProfile = {
  basic_info: {
    name?: string | null;
    email?: string | null;
    phone?: string | null;
    location?: string | null;
    years_of_experience?: number | null;
    current_title?: string | null;
    target_role?: string | null;
  };
  summary?: string | null;
  education: {
    institution?: string | null;
    degree?: string | null;
    major?: string | null;
    coursework?: string[];
    start?: ResumeDate | null;
    end?: ResumeDate | null;
  }[];
  experience: {
    company?: string | null;
    position?: string | null;
    start?: ResumeDate | null;
    end?: ResumeDate | null;
    description?: string | null;
    achievements?: string[];
    technologies?: string[];
  }[];
  projects: {
    name?: string | null;
    role?: string | null;
    description?: string | null;
    technologies?: string[];
    achievements?: string[];
  }[];
  skills: { name: string; category?: string | null }[];
  certifications: { name?: string | null; issuer?: string | null }[];
  extraction_warnings: { message: string }[];
  unmapped_blocks: { text: string; section?: string | null }[];
};

export type ResumeDraft = {
  resume_id: string;
  profile: CandidateProfile;
};
