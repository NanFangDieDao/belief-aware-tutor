// 由 scripts/gen-api.mjs 生成，请勿手改。
export interface paths {
    "/api/v1/auth/login": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Login */
        post: operations["login_api_v1_auth_login_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/logout": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Logout */
        post: operations["logout_api_v1_auth_logout_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/me": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Me */
        get: operations["me_api_v1_me_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/session": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Session
         * @description 打开页面时用：没登录返回 null（200），不让浏览器控制台出现 401（第 16 轮 R16-16）。
         */
        get: operations["session_api_v1_session_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/health": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Health */
        get: operations["health_api_v1_health_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/courses": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * My Courses
         * @description 课程页的卡片（U11-03）：我任教的课程；archived=1 时连同已归档的。
         */
        get: operations["my_courses_api_v1_courses_get"];
        put?: never;
        /** Create Course */
        post: operations["create_course_api_v1_courses_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/courses/{cid}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        /** Rename Course */
        patch: operations["rename_course_api_v1_courses__cid__patch"];
        trace?: never;
    };
    "/api/v1/courses/{cid}/teachers": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Teachers */
        get: operations["teachers_api_v1_courses__cid__teachers_get"];
        put?: never;
        /** Add Teacher */
        post: operations["add_teacher_api_v1_courses__cid__teachers_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/courses/{cid}/teachers/{uid}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /** Remove Teacher */
        delete: operations["remove_teacher_api_v1_courses__cid__teachers__uid__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/teachers": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** All Teachers */
        get: operations["all_teachers_api_v1_teachers_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/invite-batches": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** All Batches */
        get: operations["all_batches_api_v1_invite_batches_get"];
        put?: never;
        /** Create Batch */
        post: operations["create_batch_api_v1_invite_batches_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/invite-batches/{batch}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Batch */
        get: operations["get_batch_api_v1_invite_batches__batch__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/invite-batches/{batch}/revoke": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Revoke Batch */
        post: operations["revoke_batch_api_v1_invite_batches__batch__revoke_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/courses/{cid}/invites": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Invites */
        get: operations["list_invites_api_v1_courses__cid__invites_get"];
        put?: never;
        /** Create Invites */
        post: operations["create_invites_api_v1_courses__cid__invites_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/courses/{cid}/invite-batches": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Invite Batches */
        get: operations["invite_batches_api_v1_courses__cid__invite_batches_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/courses/{cid}/invites/{batch}/revoke": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Revoke */
        post: operations["revoke_api_v1_courses__cid__invites__batch__revoke_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/tasks/{task_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Task */
        get: operations["get_task_api_v1_tasks__task_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/tasks/{task_id}/pause": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Pause */
        post: operations["pause_api_v1_tasks__task_id__pause_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/tasks/{task_id}/resume": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Resume */
        post: operations["resume_api_v1_tasks__task_id__resume_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/tasks/{task_id}/cancel": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Cancel */
        post: operations["cancel_api_v1_tasks__task_id__cancel_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/conversations": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** My Conversations */
        get: operations["my_conversations_api_v1_conversations_get"];
        put?: never;
        /** Create Conversation */
        post: operations["create_conversation_api_v1_conversations_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/conversations/{cid}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Conversation */
        get: operations["get_conversation_api_v1_conversations__cid__get"];
        put?: never;
        post?: never;
        /**
         * Delete Conversation
         * @description 删除对话（N8-03）：这段对话的数据一并删除，教师端随之不再显示。
         */
        delete: operations["delete_conversation_api_v1_conversations__cid__delete"];
        options?: never;
        head?: never;
        /** Patch Conversation */
        patch: operations["patch_conversation_api_v1_conversations__cid__patch"];
        trace?: never;
    };
    "/api/v1/conversations/{cid}/suggestions": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Suggestions */
        get: operations["suggestions_api_v1_conversations__cid__suggestions_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/conversations/{cid}/run": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Run Code */
        post: operations["run_code_api_v1_conversations__cid__run_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/conversations/{cid}/turns": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Send */
        post: operations["send_api_v1_conversations__cid__turns_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/conversations/{cid}/exercises": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Request Exercise */
        post: operations["request_exercise_api_v1_conversations__cid__exercises_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/exercises/{eid}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Exercise */
        get: operations["exercise_api_v1_exercises__eid__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/exercises/{eid}/submissions": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Submit */
        post: operations["submit_api_v1_exercises__eid__submissions_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/progress": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Progress */
        get: operations["progress_api_v1_progress_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/turns/{tid}/stream": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Stream */
        get: operations["stream_api_v1_turns__tid__stream_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/turns/{tid}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Turn */
        get: operations["get_turn_api_v1_turns__tid__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/turns/{tid}/feedback": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Feedback */
        post: operations["feedback_api_v1_turns__tid__feedback_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/setup": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Setup
         * @description 首次使用引导用的计数：每一步做到了没有（R16-07）。
         */
        get: operations["setup_api_v1_setup_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/courses/{cid}/insights/overview": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Overview */
        get: operations["overview_api_v1_courses__cid__insights_overview_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/courses/{cid}/insights/misconceptions": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Misconceptions */
        get: operations["misconceptions_api_v1_courses__cid__insights_misconceptions_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/courses/{cid}/insights/weak-sections": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Weak Sections */
        get: operations["weak_sections_api_v1_courses__cid__insights_weak_sections_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/courses/{cid}/insights/uncovered": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Uncovered */
        get: operations["uncovered_api_v1_courses__cid__insights_uncovered_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/courses/{cid}/conversations": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Conversations */
        get: operations["conversations_api_v1_courses__cid__conversations_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/conversations/{conv_id}/record": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Record */
        get: operations["record_api_v1_conversations__conv_id__record_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/turns/{tid}/process": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Process */
        get: operations["process_api_v1_turns__tid__process_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/courses/{cid}/students": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Students
         * @description 课程的学生名单（U11-03）：开放给他、或在本课学过的；in_scope 为假表示已不在开放范围内。disabled=1 时含已停用的。
         */
        get: operations["students_api_v1_courses__cid__students_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/courses/{cid}/students/{uid}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Student */
        get: operations["student_api_v1_courses__cid__students__uid__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/turns/{tid}/audits": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Start Audit */
        post: operations["start_audit_api_v1_turns__tid__audits_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/audits/{aid}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Audit */
        get: operations["get_audit_api_v1_audits__aid__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/audits/{aid}/stream": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Audit Stream */
        get: operations["audit_stream_api_v1_audits__aid__stream_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/models": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Models */
        get: operations["list_models_api_v1_models_get"];
        put?: never;
        /** Create Model */
        post: operations["create_model_api_v1_models_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/models/{mid}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        /** Update Model */
        patch: operations["update_model_api_v1_models__mid__patch"];
        trace?: never;
    };
    "/api/v1/models/{mid}/ping": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Ping */
        post: operations["ping_api_v1_models__mid__ping_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/models/{mid}/checkups": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Start Checkup */
        post: operations["start_checkup_api_v1_models__mid__checkups_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/checkups/compare": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Compare */
        get: operations["compare_api_v1_checkups_compare_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/checkups/{kid}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Checkup */
        get: operations["get_checkup_api_v1_checkups__kid__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/checkups/{kid}/stream": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Checkup Stream */
        get: operations["checkup_stream_api_v1_checkups__kid__stream_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/checkups/{kid}/families": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Families */
        get: operations["families_api_v1_checkups__kid__families_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/checkups/{kid}/samples": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Samples */
        get: operations["samples_api_v1_checkups__kid__samples_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/checkups/{kid}/report": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Report */
        get: operations["report_api_v1_checkups__kid__report_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/courses/{cid}/config": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Config */
        get: operations["get_config_api_v1_courses__cid__config_get"];
        /** Put Config */
        put: operations["put_config_api_v1_courses__cid__config_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/courses/{cid}/config/history": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Config History */
        get: operations["config_history_api_v1_courses__cid__config_history_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/exports": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Create Export */
        post: operations["create_export_api_v1_exports_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/courses/{cid}/exports": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Recent Exports */
        get: operations["recent_exports_api_v1_courses__cid__exports_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/exports/{eid}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Export */
        get: operations["get_export_api_v1_exports__eid__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/courses/{cid}/logs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Logs */
        get: operations["logs_api_v1_courses__cid__logs_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/courses/{cid}/lectures": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Lectures */
        get: operations["list_lectures_api_v1_courses__cid__lectures_get"];
        put?: never;
        /** Upload */
        post: operations["upload_api_v1_courses__cid__lectures_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/courses/{cid}/lectures/sample": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Enable Sample */
        post: operations["enable_sample_api_v1_courses__cid__lectures_sample_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/lectures/{lid}/versions": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Upload Version */
        post: operations["upload_version_api_v1_lectures__lid__versions_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/lectures/{lid}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Lecture */
        get: operations["lecture_api_v1_lectures__lid__get"];
        put?: never;
        post?: never;
        /** Delete Lecture */
        delete: operations["delete_lecture_api_v1_lectures__lid__delete"];
        options?: never;
        head?: never;
        /** Patch Lecture */
        patch: operations["patch_lecture_api_v1_lectures__lid__patch"];
        trace?: never;
    };
    "/api/v1/lecture-versions/{vid}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Version */
        get: operations["version_api_v1_lecture_versions__vid__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/lecture-versions/{vid}/stream": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Version Stream */
        get: operations["version_stream_api_v1_lecture_versions__vid__stream_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/lecture-versions/{vid}/sections/{n}/retry": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Retry Section */
        post: operations["retry_section_api_v1_lecture_versions__vid__sections__n__retry_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/lecture-versions/{vid}/sections/{n}/injection-ok": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Injection Ok
         * @description 把一句误判的“像是写给 AI 的话”标为正常内容，并重新整理这一节（R5-12）。
         */
        post: operations["injection_ok_api_v1_lecture_versions__vid__sections__n__injection_ok_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/lecture-versions/{vid}/layout": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Relayout
         * @description 调整切分（N8-04）：改标题、略过、恢复、合并、拆开；生成新版本，只重新整理受影响的章节。
         */
        post: operations["relayout_api_v1_lecture_versions__vid__layout_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/lectures/{lid}/resplit": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Resplit
         * @description 按现在的规则重新切分当前版本（N8-04）。
         */
        post: operations["resplit_api_v1_lectures__lid__resplit_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/lecture-versions/{vid}/review": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Review */
        get: operations["get_review_api_v1_lecture_versions__vid__review_get"];
        put?: never;
        /**
         * Start Review
         * @description 一键处理待确认（N8-07）：后台请审稿模型逐条给出处理意见并验证；教师接受之前不改动说法。
         */
        post: operations["start_review_api_v1_lecture_versions__vid__review_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/lecture-versions/{vid}/review/accept": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Accept Review
         * @description 接受处理意见（U10-01）：后台分批生效，进度见 GET …/review 的 accept。
         */
        post: operations["accept_review_api_v1_lecture_versions__vid__review_accept_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/lecture-versions/{vid}/review/restore": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Restore Review
         * @description 把没能确认、先停用的一组全部恢复（U10-01）。
         */
        post: operations["restore_review_api_v1_lecture_versions__vid__review_restore_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/lecture-versions/{vid}/review/retry": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Retry Review
         * @description “这次没处理成”的条目再处理一次（R11-02）。
         */
        post: operations["retry_review_api_v1_lecture_versions__vid__review_retry_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/claim-proposals/{pid}/decide": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Decide Proposal
         * @description “讲义这里可能写错了”的一条：按讲义、按建议改或停用（R11-03）。
         */
        post: operations["decide_proposal_api_v1_claim_proposals__pid__decide_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/claim-proposals/{pid}/revert": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Revert Proposal */
        post: operations["revert_proposal_api_v1_claim_proposals__pid__revert_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/lecture-versions/{vid}/file": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Version File */
        get: operations["version_file_api_v1_lecture_versions__vid__file_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/sections/{sid}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Section */
        get: operations["section_api_v1_sections__sid__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/chunks/{chunk_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Chunk
         * @description 教师看本课程的任意片段；学生只看自己的对话中检索到或引用的片段（DOC-05 3.2、第 5 节）。
         */
        get: operations["chunk_api_v1_chunks__chunk_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/courses/{cid}/topics": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Topics */
        get: operations["topics_api_v1_courses__cid__topics_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/topics/{tid}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Topic */
        get: operations["topic_api_v1_topics__tid__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/claims/{iid}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        /** Patch Claim */
        patch: operations["patch_claim_api_v1_claims__iid__patch"];
        trace?: never;
    };
    "/api/v1/misconceptions/{iid}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        /** Patch Misconception */
        patch: operations["patch_misconception_api_v1_misconceptions__iid__patch"];
        trace?: never;
    };
    "/api/v1/excerpts/{iid}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        /** Patch Excerpt */
        patch: operations["patch_excerpt_api_v1_excerpts__iid__patch"];
        trace?: never;
    };
    "/api/v1/courses/{cid}/kb-versions": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Kb Versions */
        get: operations["kb_versions_api_v1_courses__cid__kb_versions_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/courses/{cid}/search": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Search
         * @description 教师试检索：用当前课程知识版本检索讲义片段（FR-KB-02，供讲义页验证检索效果）。
         */
        get: operations["search_api_v1_courses__cid__search_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/groups": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Groups */
        get: operations["groups_api_v1_groups_get"];
        put?: never;
        /** Create Group */
        post: operations["create_group_api_v1_groups_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/courses/{cid}/groups": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Course Groups */
        get: operations["course_groups_api_v1_courses__cid__groups_get"];
        put?: never;
        /** Create Course Group */
        post: operations["create_course_group_api_v1_courses__cid__groups_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/groups/{gid}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /** Delete Group */
        delete: operations["delete_group_api_v1_groups__gid__delete"];
        options?: never;
        head?: never;
        /** Patch Group */
        patch: operations["patch_group_api_v1_groups__gid__patch"];
        trace?: never;
    };
    "/api/v1/courses/{cid}/scope": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Course Scope */
        get: operations["get_course_scope_api_v1_courses__cid__scope_get"];
        /**
         * Set Course Scope
         * @description 课程开放给谁：全部学生账号（all 为真），或某几个班级与个别学生；都不选就是不开放。改了立即生效。
         */
        put: operations["set_course_scope_api_v1_courses__cid__scope_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/lectures/{lid}/scope": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Scope */
        get: operations["get_scope_api_v1_lectures__lid__scope_get"];
        /**
         * Set Scope
         * @description 讲义开放给谁：随课程（mode=course），或自定（全体、某几个班级与个别学生，都不选表示不开放）。改了立即生效。
         */
        put: operations["set_scope_api_v1_lectures__lid__scope_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
}
export type webhooks = Record<string, never>;
export interface components {
    schemas: {
        /** AuditIn */
        AuditIn: {
            /** Node Id */
            node_id: string;
            /** Version Idx */
            version_idx: number;
        };
        /** BatchRow */
        BatchRow: {
            /** Batch */
            batch: string;
            /** Role */
            role: string;
            /** Count */
            count: number;
            /** Active */
            active: number;
            /** Created At */
            created_at: string;
            /** Group */
            group?: string | null;
            /** Expires At */
            expires_at?: string | null;
            /**
             * Logged In
             * @default 0
             */
            logged_in: number;
        };
        /** Best */
        Best: {
            /** Passed */
            passed: number;
            /** Total */
            total: number;
            /** Submissions */
            submissions: number;
        };
        /** Body_upload_api_v1_courses__cid__lectures_post */
        Body_upload_api_v1_courses__cid__lectures_post: {
            /**
             * File
             * Format: binary
             */
            file: string;
            /** Title */
            title?: string | null;
            /** Note */
            note?: string | null;
            /**
             * Force
             * @default false
             */
            force: boolean;
        };
        /** Body_upload_version_api_v1_lectures__lid__versions_post */
        Body_upload_version_api_v1_lectures__lid__versions_post: {
            /**
             * File
             * Format: binary
             */
            file: string;
            /** Note */
            note?: string | null;
        };
        /** ChoiceOption */
        ChoiceOption: {
            /** Key */
            key: string;
            /** Text */
            text: string;
        };
        /** ChunkOut */
        ChunkOut: {
            /** Id */
            id: number;
            /** Text */
            text: string;
            /** Loc */
            loc?: string | null;
            /** Section */
            section: {
                [key: string]: unknown;
            };
            lecture: components["schemas"]["Ref"];
            /** Topic Id */
            topic_id?: number | null;
        };
        /** ChunkRow */
        ChunkRow: {
            /** Id */
            id: number;
            /** N */
            n: number;
            /** Text */
            text: string;
            /** Loc */
            loc?: string | null;
            /** Has Embedding */
            has_embedding: boolean;
        };
        /** Citation */
        Citation: {
            /** N */
            n: number;
            /** Chunk Id */
            chunk_id: number;
            /** Lecture */
            lecture: string;
            /** Section */
            section: string;
            /** Page */
            page?: string | null;
        };
        /** ClaimOut */
        ClaimOut: {
            /** Id */
            id: number;
            /** Code */
            code: string;
            /** Text */
            text: string;
            /**
             * Kind
             * @enum {string}
             */
            kind: "exec" | "concept";
            /** Probe */
            probe?: string | null;
            /** Status */
            status: string;
            /** Value */
            value?: number | null;
            /** Reason */
            reason?: string | null;
            /** Negation */
            negation?: string | null;
            /** Evidence */
            evidence?: {
                [key: string]: unknown;
            } | null;
            /**
             * Src
             * @default []
             */
            src: number[];
            /** Updated At */
            updated_at: string;
        };
        /** ClaimPatch */
        ClaimPatch: {
            /**
             * Action
             * @enum {string}
             */
            action: "confirm" | "disable" | "edit";
            /** Text */
            text?: string | null;
            /** Probe */
            probe?: string | null;
        };
        /** CodeRun */
        CodeRun: {
            /** Ok */
            ok: boolean;
            /** Stdout */
            stdout: string;
            /** Stderr */
            stderr: string;
        };
        /** ConfigIn */
        ConfigIn: {
            /** Tutor Model Id */
            tutor_model_id: number;
            /** Reviewer Model Id */
            reviewer_model_id: number;
            /**
             * Guard Level
             * @enum {string}
             */
            guard_level: "auto" | "full" | "scheduled" | "off";
            /** Embedding Model Id */
            embedding_model_id?: number | null;
            /** Tutor Params */
            tutor_params?: {
                [key: string]: unknown;
            };
            /** Note */
            note?: string | null;
        };
        /** ConversationIn */
        ConversationIn: {
            /** Course Id */
            course_id: number;
            /** Scope */
            scope?: string[] | null;
        };
        /** ConversationPage */
        ConversationPage: {
            /** Items */
            items: components["schemas"]["ConversationRow"][];
            /** Total */
            total: number;
            /** Page */
            page: number;
            /** Size */
            size: number;
        };
        /** ConversationPatch */
        ConversationPatch: {
            /** Title */
            title?: string | null;
            /** Archived */
            archived?: boolean | null;
        };
        /** ConversationRow */
        ConversationRow: {
            /** Id */
            id: number;
            /** Course Id */
            course_id: number;
            /** Title */
            title: string | null;
            /** N Turns */
            n_turns: number;
            /**
             * Empty
             * @default false
             */
            empty: boolean;
            /** Started At */
            started_at: string;
            /** Last Active At */
            last_active_at: string;
        };
        /** ConversationView */
        ConversationView: {
            /** Id */
            id: number;
            /** Course Id */
            course_id: number;
            /** Title */
            title: string | null;
            /** Archived */
            archived: boolean;
            /** Started At */
            started_at: string;
            /** Last Active At */
            last_active_at: string;
            /** Busy */
            busy: boolean;
            /** Turns */
            turns: components["schemas"]["TurnView"][];
            /** Suggestions */
            suggestions?: components["schemas"]["Suggestion"][] | null;
        };
        /** Correction */
        Correction: {
            /** Present */
            present: boolean;
            /** Old Quote */
            old_quote: string | null;
            /**
             * Prior
             * @default true
             */
            prior: boolean;
        };
        /**
         * CourseCard
         * @description 课程页的卡片（U11-03）。
         */
        CourseCard: {
            /** Id */
            id: number;
            /** Name */
            name: string;
            /**
             * Configured
             * @default true
             */
            configured: boolean;
            /** Domain */
            domain?: string | null;
            /**
             * Has Code
             * @default true
             */
            has_code: boolean;
            /**
             * Domain Auto
             * @default false
             */
            domain_auto: boolean;
            /**
             * Archived
             * @default false
             */
            archived: boolean;
            /**
             * Name Auto
             * @default false
             */
            name_auto: boolean;
            /**
             * Ended
             * @default false
             */
            ended: boolean;
            /**
             * Lectures
             * @default 0
             */
            lectures: number;
            /**
             * Scope
             * @default 不开放
             */
            scope: string;
            /**
             * Closed
             * @default true
             */
            closed: boolean;
            /**
             * Students
             * @default 0
             */
            students: number;
            /**
             * Pending
             * @default 0
             */
            pending: number;
            /**
             * Active 7D
             * @default 0
             */
            active_7d: number;
            /** Active Week */
            active_week?: number[];
            /**
             * Updated At
             * @default
             */
            updated_at: string;
        };
        /** CourseCreated */
        CourseCreated: {
            /** Id */
            id: number;
            /** Name */
            name: string;
            /** Created At */
            created_at: string;
            /**
             * Configured
             * @default false
             */
            configured: boolean;
            /**
             * With Sample
             * @default false
             */
            with_sample: boolean;
        };
        /** CourseIn */
        CourseIn: {
            /**
             * Name
             * @default
             */
            name: string;
            /**
             * With Sample
             * @default false
             */
            with_sample: boolean;
            /** Copy Config From */
            copy_config_from?: number | null;
        };
        /** CourseName */
        CourseName: {
            /** Id */
            id: number;
            /** Name */
            name: string;
            /**
             * Archived
             * @default false
             */
            archived: boolean;
        };
        /** CourseOut */
        CourseOut: {
            /** Id */
            id: number;
            /** Name */
            name: string;
            /**
             * Configured
             * @default true
             */
            configured: boolean;
            /** Domain */
            domain?: string | null;
            /**
             * Has Code
             * @default true
             */
            has_code: boolean;
            /**
             * Domain Auto
             * @default false
             */
            domain_auto: boolean;
            /**
             * Archived
             * @default false
             */
            archived: boolean;
            /**
             * Name Auto
             * @default false
             */
            name_auto: boolean;
            /**
             * Ended
             * @default false
             */
            ended: boolean;
        };
        /** CourseRef */
        CourseRef: {
            /** Label */
            label: string;
            /** Closed */
            closed: boolean;
        };
        /**
         * CourseRename
         * @description 修改课程（U4-11；N8-01 加课程领域与有没有代码）：只改给出的字段。
         */
        CourseRename: {
            /** Name */
            name?: string | null;
            /** Domain */
            domain?: string | null;
            /** Has Code */
            has_code?: boolean | null;
            /**
             * Auto Name
             * @default false
             */
            auto_name: boolean;
            /** Archived */
            archived?: boolean | null;
        };
        /** CourseScopeOut */
        CourseScopeOut: {
            /** All */
            all: boolean;
            /** Groups */
            groups: components["schemas"]["GroupRef"][];
            /** Users */
            users: components["schemas"]["StudentRef"][];
            /** Closed */
            closed: boolean;
            /** Students */
            students: number;
        };
        /** CourseScopeRef */
        CourseScopeRef: {
            /** Label */
            label: string;
            /** Closed */
            closed: boolean;
        };
        /** ExcerptOut */
        ExcerptOut: {
            /** Id */
            id: number;
            /** Code */
            code: string;
            /** Text */
            text: string;
            /** Source */
            source: string;
            /** Loc */
            loc?: string | null;
            /** Status */
            status: string;
        };
        /** ExcerptPatch */
        ExcerptPatch: {
            /**
             * Action
             * @enum {string}
             */
            action: "confirm" | "enable" | "disable" | "edit";
            /** Text */
            text?: string | null;
        };
        /** ExerciseRequest */
        ExerciseRequest: {
            /** Section Id */
            section_id?: number | null;
            /**
             * Difficulty
             * @default 基础
             * @enum {string}
             */
            difficulty: "基础" | "提高";
        };
        /**
         * ExerciseRetry
         * @description 这一轮要出的题没出成（W10-04）：学生端在回复下写“这次没出成题”，“再试一次”按这一节重出；认不出节时为空。
         */
        ExerciseRetry: {
            /** Section Id */
            section_id?: number | null;
            /** Title */
            title?: string | null;
        };
        /** ExerciseView */
        ExerciseView: {
            /** Id */
            id: number;
            /** Title */
            title: string;
            /** Statement */
            statement: string;
            /** Starter Code */
            starter_code: string;
            /** Difficulty */
            difficulty: string;
            /** Status */
            status: string;
            best?: components["schemas"]["Best"] | null;
            /**
             * Kind
             * @default code
             * @enum {string}
             */
            kind: "code" | "choice" | "judge" | "fill" | "short";
            /** Options */
            options?: components["schemas"]["ChoiceOption"][] | null;
            /** Blanks */
            blanks?: number | null;
            reveal?: components["schemas"]["Reveal"] | null;
        };
        /** ExportIn */
        ExportIn: {
            /** Course Id */
            course_id: number;
            /** Since */
            since?: string | null;
            /** Until */
            until?: string | null;
        };
        /**
         * ExportRow
         * @description 最近导出（第 13 轮 U13-03）：本课 24 小时内发起的导出。status：done 可下载、running 打包中、failed 失败、lost 服务重启后中断。
         */
        ExportRow: {
            /** Export Id */
            export_id: string;
            /** Created At */
            created_at: string;
            /** By */
            by: string;
            /** Since */
            since?: string | null;
            /** Until */
            until?: string | null;
            /**
             * Status
             * @enum {string}
             */
            status: "done" | "running" | "failed" | "lost";
            /** Size */
            size?: number | null;
            /** Expires At */
            expires_at: string;
            /** Download */
            download: string;
        };
        /** FailedTest */
        FailedTest: {
            /** Name */
            name: string;
            /** Hint */
            hint: string;
        };
        /** FeedbackIn */
        FeedbackIn: {
            /** Value */
            value: number;
        };
        /** GroupIn */
        GroupIn: {
            /** Name */
            name: string;
        };
        /** GroupPatch */
        GroupPatch: {
            /** Name */
            name?: string | null;
            /** Add */
            add?: number[];
            /** Remove */
            remove?: number[];
        };
        /** GroupRef */
        GroupRef: {
            /** Id */
            id: number;
            /** Name */
            name: string;
        };
        /** GroupRow */
        GroupRow: {
            /** Id */
            id: number;
            /** Name */
            name: string;
            /** Members */
            members: number[];
            /**
             * Courses
             * @default []
             */
            courses: components["schemas"]["GroupRef"][];
        };
        /** GroupsOut */
        GroupsOut: {
            /** Groups */
            groups: components["schemas"]["GroupRow"][];
            /** Students */
            students: components["schemas"]["StudentRef"][];
        };
        /** HTTPValidationError */
        HTTPValidationError: {
            /** Detail */
            detail?: components["schemas"]["ValidationError"][];
        };
        /** HealthOut */
        HealthOut: {
            /**
             * Status
             * @enum {string}
             */
            status: "ok" | "degraded";
            /** Detail */
            detail?: {
                [key: string]: unknown;
            } | null;
        };
        /**
         * InjectionOk
         * @description 把识别为“像是写给 AI 的话”的一句标为正常讲义内容（R5-12）。
         */
        InjectionOk: {
            /** Sentence */
            sentence: string;
        };
        /** InviteBatch */
        InviteBatch: {
            /** Batch */
            batch: string;
            /** Items */
            items: components["schemas"]["InviteRow"][];
        };
        /** InviteCode */
        InviteCode: {
            /** Login Name */
            login_name: string;
            /** Invite Code */
            invite_code: string;
        };
        /** InviteCreated */
        InviteCreated: {
            /** Batch */
            batch: string;
            /** Items */
            items: components["schemas"]["InviteCode"][];
        };
        /** InviteIn */
        InviteIn: {
            /**
             * Role
             * @enum {string}
             */
            role: "student" | "teacher";
            /** Count */
            count: number;
            /** Batch */
            batch: string;
            /** Expires At */
            expires_at?: string | null;
            /** Group Id */
            group_id?: number | null;
            /** Group */
            group?: string | null;
        };
        /** InviteRow */
        InviteRow: {
            /** Login Name */
            login_name: string;
            /** Role */
            role: string;
            /** Course Id */
            course_id: number | null;
            /** Disabled */
            disabled: boolean;
            /** Expires At */
            expires_at: string | null;
            /** Last Login At */
            last_login_at: string | null;
        };
        /** KbVersionRow */
        KbVersionRow: {
            /** N */
            n: number;
            /** Id */
            id: number;
            /** Reason */
            reason: string;
            /** Sha256 */
            sha256: string;
            /** Created At */
            created_at: string;
            /** Created By */
            created_by?: string | null;
            /** Topics */
            topics: number;
            /** Claims */
            claims: number;
            /** Misconceptions */
            misconceptions: number;
        };
        /** LayoutIn */
        LayoutIn: {
            /** Ops */
            ops: components["schemas"]["LayoutOp"][];
        };
        /**
         * LayoutOp
         * @description 讲义页调整切分（N8-04）：改标题、略过、恢复、与下一节合并、在第 at 段之前拆开（at 从 2 起）。
         */
        LayoutOp: {
            /**
             * Op
             * @enum {string}
             */
            op: "rename" | "skip" | "restore" | "merge" | "split";
            /** N */
            n: number;
            /** Title */
            title?: string | null;
            /** At */
            at?: number | null;
        };
        /** LectureDetail */
        LectureDetail: {
            /** Id */
            id: number;
            /** Title */
            title: string;
            /** Is Sample */
            is_sample: boolean;
            /** Status */
            status: string;
            /** Created At */
            created_at: string;
            /**
             * @default {
             *       "mode": "course",
             *       "all": false,
             *       "groups": [],
             *       "users": [],
             *       "closed": false
             *     }
             */
            scope: components["schemas"]["LectureScopeOut"];
            current?: components["schemas"]["VersionOut"] | null;
            latest?: components["schemas"]["VersionOut"] | null;
            /** Versions */
            versions: components["schemas"]["VersionOut"][];
            /** Sections */
            sections: components["schemas"]["SectionRow"][];
        };
        /** LectureOut */
        LectureOut: {
            /** Id */
            id: number;
            /** Title */
            title: string;
            /** Is Sample */
            is_sample: boolean;
            /** Status */
            status: string;
            /** Created At */
            created_at: string;
            /**
             * @default {
             *       "mode": "course",
             *       "all": false,
             *       "groups": [],
             *       "users": [],
             *       "closed": false
             *     }
             */
            scope: components["schemas"]["LectureScopeOut"];
            current?: components["schemas"]["VersionOut"] | null;
            latest?: components["schemas"]["VersionOut"] | null;
        };
        /** LecturePatch */
        LecturePatch: {
            /** Title */
            title?: string | null;
            /** Status */
            status?: ("active" | "disabled") | null;
        };
        /**
         * LectureScopeOut
         * @description 讲义开放给谁（N8-05）：mode 为 course 时随课程（U11-03），为 custom 时按 all / groups / users，都空就是不开放。
         */
        LectureScopeOut: {
            /**
             * Mode
             * @default course
             * @enum {string}
             */
            mode: "course" | "custom";
            /**
             * All
             * @default false
             */
            all: boolean;
            /**
             * Groups
             * @default []
             */
            groups: components["schemas"]["ScopeRef"][];
            /**
             * Users
             * @default []
             */
            users: components["schemas"]["ScopeUser"][];
            /**
             * Closed
             * @default false
             */
            closed: boolean;
            course?: components["schemas"]["CourseScopeRef"] | null;
        };
        /** LoginIn */
        LoginIn: {
            /** Login Name */
            login_name: string;
            /** Invite Code */
            invite_code: string;
        };
        /** MeOut */
        MeOut: {
            user: components["schemas"]["UserOut"];
            /** Courses */
            courses: components["schemas"]["CourseOut"][];
        };
        /** MisconceptionOut */
        MisconceptionOut: {
            /** Id */
            id: number;
            /** Code */
            code: string;
            /** Text */
            text: string;
            /** Implies */
            implies: {
                [key: string]: number;
            };
            /** Phrasings */
            phrasings: string[];
            /** Status */
            status: string;
            /** Reason */
            reason?: string | null;
            /**
             * Src
             * @default []
             */
            src: number[];
        };
        /** MisconceptionPatch */
        MisconceptionPatch: {
            /**
             * Action
             * @enum {string}
             */
            action: "confirm" | "disable" | "edit";
            /** Text */
            text?: string | null;
            /** Implies */
            implies?: {
                [key: string]: number;
            } | null;
            /** Phrasings */
            phrasings?: string[] | null;
        };
        /** ModelIn */
        ModelIn: {
            /** Name */
            name: string;
            /** Base Url */
            base_url: string;
            /** Model Name */
            model_name: string;
            /** Api Key Env */
            api_key_env?: string | null;
            /** Endpoint Key */
            endpoint_key?: string | null;
            /**
             * Source
             * @default cloud
             * @enum {string}
             */
            source: "cloud" | "local";
            /**
             * Max Concurrency
             * @default 4
             */
            max_concurrency: number;
            /** Default Params */
            default_params?: {
                [key: string]: unknown;
            };
            /**
             * Strip Think
             * @default true
             */
            strip_think: boolean;
            /**
             * Purpose
             * @default chat
             * @enum {string}
             */
            purpose: "chat" | "embedding";
        };
        /** ModelPatch */
        ModelPatch: {
            /** Base Url */
            base_url?: string | null;
            /** Model Name */
            model_name?: string | null;
            /** Api Key Env */
            api_key_env?: string | null;
            /** Endpoint Key */
            endpoint_key?: string | null;
            /** Source */
            source?: ("cloud" | "local") | null;
            /** Max Concurrency */
            max_concurrency?: number | null;
            /** Default Params */
            default_params?: {
                [key: string]: unknown;
            } | null;
            /** Strip Think */
            strip_think?: boolean | null;
            /** Disabled */
            disabled?: boolean | null;
        };
        /**
         * Offer
         * @description 练题入口（N8-00）：导师认为这一轮讲完适合练一道时，在回复下面给出的节。
         */
        Offer: {
            /** Section Id */
            section_id: number;
            /** Title */
            title: string;
        };
        /** ProgressLecture */
        ProgressLecture: {
            /** Id */
            id: number;
            /** Title */
            title: string;
            /** Sample */
            sample: boolean;
            /** Sections */
            sections: components["schemas"]["ProgressSection"][];
        };
        /** ProgressOut */
        ProgressOut: {
            /** Lectures */
            lectures: components["schemas"]["ProgressLecture"][];
            summary: components["schemas"]["ProgressSummary"];
        };
        /** ProgressSection */
        ProgressSection: {
            /** Section Id */
            section_id: number;
            /** N */
            n: number;
            /** Title */
            title: string;
            /**
             * State
             * @enum {string}
             */
            state: "new" | "learned" | "practiced" | "review";
            /** Last Seen At */
            last_seen_at: string | null;
            /** Submissions */
            submissions: number;
            /** Passed */
            passed: boolean;
        };
        /** ProgressSummary */
        ProgressSummary: {
            /** Sections */
            sections: number;
            /** Learned */
            learned: number;
            /** Practiced */
            practiced: number;
            /** Review */
            review: number;
        };
        /** Ref */
        Ref: {
            /** Id */
            id: number;
            /** Title */
            title: string;
        };
        /** RetryOut */
        RetryOut: {
            /** Task Id */
            task_id: number;
            /** Stream */
            stream: string;
        };
        /**
         * Reveal
         * @description 揭晓后的答案（R16-11）：正确选项、学生所选、讲解；sentence 是结果区的一句话。
         */
        Reveal: {
            /** Answer */
            answer: string;
            /**
             * Picked
             * @default
             */
            picked: string;
            /**
             * Explain
             * @default
             */
            explain: string;
            /**
             * Sentence
             * @default
             */
            sentence: string;
        };
        /** ReviewAccept */
        ReviewAccept: {
            /** Exclude */
            exclude?: number[];
        };
        /** ReviewDecide */
        ReviewDecide: {
            /** Choice */
            choice: string;
        };
        /** ReviewItem */
        ReviewItem: {
            /** Id */
            id: number;
            /** Claim Id */
            claim_id: number;
            /**
             * Kind
             * @default claim
             */
            kind: string;
            /** Code */
            code: string;
            /** Topic Id */
            topic_id: number;
            /** Topic */
            topic: string;
            /** Before */
            before: string;
            /** Before Probe */
            before_probe?: string | null;
            /** Action */
            action: string;
            /** Outcome */
            outcome: string;
            /** Text */
            text?: string | null;
            /** Probe */
            probe?: string | null;
            /** Reason */
            reason?: string | null;
            /** Why */
            why?: string | null;
            /** Status */
            status: string;
            /** To Status */
            to_status?: string | null;
            /**
             * Stale
             * @default false
             */
            stale: boolean;
            /**
             * Fallback
             * @default false
             */
            fallback: boolean;
            /**
             * Restored
             * @default false
             */
            restored: boolean;
            /** Current Id */
            current_id?: number | null;
            /**
             * Source
             * @default []
             */
            source: components["schemas"]["SourcePara"][];
            /** Hold */
            hold?: string | null;
            /** Fail */
            fail?: {
                [key: string]: unknown;
            } | null;
            /** Choice */
            choice?: string | null;
        };
        /** ReviewOut */
        ReviewOut: {
            /** Version Id */
            version_id: number;
            /** Pending */
            pending: number;
            /** Counts */
            counts: {
                [key: string]: number;
            };
            /** Items */
            items: components["schemas"]["ReviewItem"][];
            task?: components["schemas"]["ReviewTask"] | null;
            accept?: components["schemas"]["ReviewTask"] | null;
            /**
             * Accepted
             * @default false
             */
            accepted: boolean;
        };
        /**
         * ReviewTask
         * @description 一键处理进行中 done/total 是已处理的条数与待确认总数；结束后是知识点数（U10-01）。接受的进度同样按条数。
         */
        ReviewTask: {
            /** Id */
            id: number;
            /** Status */
            status: string;
            /** Done */
            done: number;
            /** Total */
            total: number;
        };
        /** RevokeOut */
        RevokeOut: {
            /** Batch */
            batch: string;
            /** Revoked */
            revoked: number;
        };
        /** RunIn */
        RunIn: {
            /** Code */
            code: string;
        };
        /** RunOut */
        RunOut: {
            /** Ok */
            ok: boolean;
            /** Stdout */
            stdout: string;
            /** Stderr */
            stderr: string;
            /** Elapsed Ms */
            elapsed_ms: number;
            /** Limited */
            limited: string | null;
            /**
             * Truncated
             * @default false
             */
            truncated: boolean;
        };
        /** ScopeIn */
        ScopeIn: {
            /**
             * Mode
             * @default custom
             * @enum {string}
             */
            mode: "course" | "custom";
            /**
             * All
             * @default false
             */
            all: boolean;
            /** Groups */
            groups?: number[];
            /** Users */
            users?: number[];
        };
        /** ScopeOut */
        ScopeOut: {
            /**
             * Mode
             * @default custom
             * @enum {string}
             */
            mode: "course" | "custom";
            /** All */
            all: boolean;
            /** Groups */
            groups: components["schemas"]["GroupRef"][];
            /** Users */
            users: components["schemas"]["StudentRef"][];
            /**
             * Closed
             * @default false
             */
            closed: boolean;
            course?: components["schemas"]["CourseRef"] | null;
        };
        /** ScopeRef */
        ScopeRef: {
            /** Id */
            id: number;
            /** Name */
            name: string;
        };
        /** ScopeUser */
        ScopeUser: {
            /** Id */
            id: number;
            /** Login Name */
            login_name: string;
        };
        /** SearchHit */
        SearchHit: {
            /** Chunk Id */
            chunk_id: number;
            /** Text */
            text: string;
            /** Lecture */
            lecture: string;
            /** Lecture Id */
            lecture_id: number;
            /** Section */
            section: string;
            /** Section N */
            section_n: number;
            /** Page */
            page?: string | null;
            /** Topic Id */
            topic_id?: number | null;
            /** Score */
            score: number;
            /** Source */
            source: string;
        };
        /** SectionOut */
        SectionOut: {
            /** Id */
            id: number;
            /** N */
            n: number;
            /** Title */
            title: string;
            /** Text */
            text: string;
            /** Status */
            status: string;
            /** Error */
            error?: string | null;
            /** Loc From */
            loc_from?: string | null;
            /** Loc To */
            loc_to?: string | null;
            /**
             * Kind
             * @default body
             */
            kind: string;
            /** Skip Reason */
            skip_reason?: string | null;
            /** Path */
            path?: string | null;
            /**
             * Paragraphs
             * @default []
             */
            paragraphs: string[];
            lecture: components["schemas"]["Ref"];
            /** Version */
            version: {
                [key: string]: unknown;
            };
            /** Topic Id */
            topic_id?: number | null;
            /** Chunks */
            chunks: components["schemas"]["ChunkRow"][];
        };
        /** SectionRow */
        SectionRow: {
            /** Id */
            id: number;
            /** N */
            n: number;
            /** Title */
            title: string;
            /** Status */
            status: string;
            /** Error */
            error?: string | null;
            /** Loc From */
            loc_from?: string | null;
            /** Loc To */
            loc_to?: string | null;
            /**
             * Kind
             * @default body
             */
            kind: string;
            /** Skip Reason */
            skip_reason?: string | null;
            /** Path */
            path?: string | null;
            /**
             * Size
             * @default 0
             */
            size: number;
            topic?: components["schemas"]["TopicBrief"] | null;
            /** Claims */
            claims: number;
            /** Effective */
            effective: number;
            /** Pending */
            pending: number;
        };
        /**
         * SetupView
         * @description 首次使用的进度（第 16 轮 R16-07）：登记模型 → 体检 → 建课程 → 导入讲义 → 开放 → 生成学生账号。
         */
        SetupView: {
            /** Models */
            models: number;
            /** Checkups */
            checkups: number;
            /** Courses */
            courses: number;
            /** Course Id */
            course_id: number | null;
            /** Configured */
            configured: number;
            /** Lectures */
            lectures: number;
            /** Opened */
            opened: number;
            /** Students */
            students: number;
        };
        /** SourcePara */
        SourcePara: {
            /** N */
            n: number;
            /** Text */
            text: string;
        };
        /** StudentRef */
        StudentRef: {
            /** Id */
            id: number;
            /** Login Name */
            login_name: string;
        };
        /** SubmissionAccepted */
        SubmissionAccepted: {
            /** Submission Id */
            submission_id: number;
            /** Passed */
            passed: number;
            /** Total */
            total: number;
            /** Failed */
            failed: components["schemas"]["FailedTest"][];
            /** Error */
            error: string | null;
            /**
             * Not Run
             * @default false
             */
            not_run: boolean;
            /**
             * Sentence
             * @default
             */
            sentence: string;
            reveal?: components["schemas"]["Reveal"] | null;
            /** Turn Id */
            turn_id: number;
            /** Stream */
            stream: string;
        };
        /**
         * SubmissionIn
         * @description 编程题交 code；选择题、简答题交 answer；判断题交 answer（T / F）与可选的 reason；填空题交 blanks（逐空）。
         */
        SubmissionIn: {
            /** Code */
            code?: string | null;
            /** Answer */
            answer?: string | null;
            /** Blanks */
            blanks?: string[] | null;
            /** Reason */
            reason?: string | null;
        };
        /** SubmissionView */
        SubmissionView: {
            /** Exercise Id */
            exercise_id: number;
            /** Passed */
            passed: number;
            /** Total */
            total: number;
            /** Failed */
            failed: components["schemas"]["FailedTest"][];
            /** Error */
            error: string | null;
            /**
             * Not Run
             * @default false
             */
            not_run: boolean;
            /**
             * Kind
             * @default code
             */
            kind: string;
            /**
             * Title
             * @default
             */
            title: string;
        };
        /** Suggestion */
        Suggestion: {
            /** Label */
            label: string;
            /** Text */
            text: string;
        };
        /** TaskBrief */
        TaskBrief: {
            /** Id */
            id: number;
            /** Status */
            status: string;
            /** Done */
            done: number;
            /** Total */
            total: number;
            /**
             * Retry
             * @default false
             */
            retry: boolean;
        };
        /** TaskOut */
        TaskOut: {
            /** Id */
            id: number;
            /** Kind */
            kind: string;
            /** Status */
            status: string;
            /** Progress Done */
            progress_done: number;
            /** Progress Total */
            progress_total: number;
            /** Error */
            error: string | null;
            /** Created At */
            created_at: string;
            /** Started At */
            started_at: string | null;
            /** Finished At */
            finished_at: string | null;
        };
        /**
         * TeacherAccount
         * @description 设置 › 教师账号（U11-03）。
         */
        TeacherAccount: {
            /** Id */
            id: number;
            /** Login Name */
            login_name: string;
            /** Display Name */
            display_name: string;
            /** Disabled */
            disabled: boolean;
            /** Last Login At */
            last_login_at: string | null;
            /** Admin */
            admin: boolean;
            /** Batch */
            batch: string | null;
            /** Courses */
            courses: components["schemas"]["CourseName"][];
        };
        /** TeacherAdd */
        TeacherAdd: {
            /** User Id */
            user_id: number;
        };
        /** TeacherRow */
        TeacherRow: {
            /** Id */
            id: number;
            /** Login Name */
            login_name: string;
            /** Display Name */
            display_name: string;
            /** Joined At */
            joined_at: string;
            /** Disabled */
            disabled: boolean;
            /** Last Login At */
            last_login_at: string | null;
        };
        /** TopicBrief */
        TopicBrief: {
            /** Id */
            id: number;
            /** Code */
            code: string;
            /** Name */
            name: string;
        };
        /** TopicOut */
        TopicOut: {
            /** Id */
            id: number;
            /** Code */
            code: string;
            /** Name */
            name: string;
            /** Lecture */
            lecture: {
                [key: string]: unknown;
            };
            /** Section */
            section: {
                [key: string]: unknown;
            };
            /** Version */
            version: {
                [key: string]: unknown;
            };
            /** Claims */
            claims: components["schemas"]["ClaimOut"][];
            /** Relations */
            relations: {
                [key: string]: unknown;
            }[];
            /** Dropped Relations */
            dropped_relations: {
                [key: string]: unknown;
            }[];
            /** Misconceptions */
            misconceptions: components["schemas"]["MisconceptionOut"][];
            /** Excerpts */
            excerpts: components["schemas"]["ExcerptOut"][];
            /** New Id */
            new_id?: number | null;
        };
        /** TopicRow */
        TopicRow: {
            /** Id */
            id: number;
            /** Code */
            code: string;
            /** Name */
            name: string;
            /** Lecture */
            lecture: {
                [key: string]: unknown;
            };
            /** Section */
            section: {
                [key: string]: unknown;
            };
            /** Claims */
            claims: number;
            /** Effective */
            effective: number;
            /** Pending Claims */
            pending_claims: number;
            /** Misconceptions */
            misconceptions: number;
            /** Pending Misconceptions */
            pending_misconceptions: number;
        };
        /** TurnAccepted */
        TurnAccepted: {
            /** Turn Id */
            turn_id: number;
            /** Seq */
            seq: number;
            /** Stream */
            stream: string;
        };
        /** TurnIn */
        TurnIn: {
            /** Text */
            text: string;
            /** Code */
            code?: string | null;
        };
        /** TurnView */
        TurnView: {
            /** Turn Id */
            turn_id: number;
            /** Seq */
            seq: number;
            /** Kind */
            kind: string;
            /** Status */
            status: string;
            /** Student Text */
            student_text: string;
            /** Code */
            code: string | null;
            /** Text */
            text: string | null;
            /** Feedback */
            feedback: number | null;
            /** Error Code */
            error_code: string | null;
            correction: components["schemas"]["Correction"];
            /** Code Runs */
            code_runs: components["schemas"]["CodeRun"][];
            /** Citations */
            citations: components["schemas"]["Citation"][];
            /** References */
            references: components["schemas"]["Citation"][];
            exercise: components["schemas"]["ExerciseView"] | null;
            submission: components["schemas"]["SubmissionView"] | null;
            offer?: components["schemas"]["Offer"] | null;
            exercise_failed?: components["schemas"]["ExerciseRetry"] | null;
            /** Error */
            error?: string | null;
            /**
             * Retryable
             * @default false
             */
            retryable: boolean;
            /** Created At */
            created_at: string;
            /** Finished At */
            finished_at: string | null;
        };
        /** UploadOut */
        UploadOut: {
            /** Lecture Id */
            lecture_id: number;
            /** Version Id */
            version_id: number;
            /** Task Id */
            task_id: number;
            /** Stream */
            stream: string;
        };
        /** UserOut */
        UserOut: {
            /** Id */
            id: number;
            /** Login Name */
            login_name: string;
            /** Display Name */
            display_name: string;
            /**
             * Role
             * @enum {string}
             */
            role: "student" | "teacher";
            /**
             * Is Admin
             * @default false
             */
            is_admin: boolean;
        };
        /** ValidationError */
        ValidationError: {
            /** Location */
            loc: (string | number)[];
            /** Message */
            msg: string;
            /** Error Type */
            type: string;
            /** Input */
            input?: unknown;
            /** Context */
            ctx?: Record<string, never>;
        };
        /** VersionOut */
        VersionOut: {
            /** Id */
            id: number;
            /** Version No */
            version_no: number;
            /** File Name */
            file_name: string;
            /** File Type */
            file_type: string;
            /** Size Bytes */
            size_bytes?: number | null;
            /** Note */
            note?: string | null;
            /** Status */
            status: string;
            /** Error Code */
            error_code?: string | null;
            /** Error */
            error?: string | null;
            /** Summary */
            summary?: {
                [key: string]: unknown;
            } | null;
            task?: components["schemas"]["TaskBrief"] | null;
            /** Queue Ahead */
            queue_ahead?: number | null;
            /** Created At */
            created_at: string;
            /** Finished At */
            finished_at?: string | null;
            /** Stream */
            stream: string;
        };
    };
    responses: never;
    parameters: never;
    requestBodies: never;
    headers: never;
    pathItems: never;
}
export type $defs = Record<string, never>;
export interface operations {
    login_api_v1_auth_login_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["LoginIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MeOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    logout_api_v1_auth_logout_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    me_api_v1_me_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MeOut"];
                };
            };
        };
    };
    session_api_v1_session_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MeOut"] | null;
                };
            };
        };
    };
    health_api_v1_health_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HealthOut"];
                };
            };
        };
    };
    my_courses_api_v1_courses_get: {
        parameters: {
            query?: {
                archived?: boolean;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CourseCard"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_course_api_v1_courses_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CourseIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CourseCreated"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    rename_course_api_v1_courses__cid__patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                cid: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CourseRename"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CourseOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    teachers_api_v1_courses__cid__teachers_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                cid: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TeacherRow"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    add_teacher_api_v1_courses__cid__teachers_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                cid: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["TeacherAdd"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TeacherRow"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    remove_teacher_api_v1_courses__cid__teachers__uid__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                cid: number;
                uid: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TeacherRow"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    all_teachers_api_v1_teachers_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TeacherAccount"][];
                };
            };
        };
    };
    all_batches_api_v1_invite_batches_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BatchRow"][];
                };
            };
        };
    };
    create_batch_api_v1_invite_batches_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["InviteIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["InviteCreated"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_batch_api_v1_invite_batches__batch__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                batch: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["InviteBatch"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    revoke_batch_api_v1_invite_batches__batch__revoke_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                batch: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RevokeOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_invites_api_v1_courses__cid__invites_get: {
        parameters: {
            query: {
                batch: string;
            };
            header?: never;
            path: {
                cid: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["InviteBatch"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_invites_api_v1_courses__cid__invites_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                cid: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["InviteIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["InviteCreated"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    invite_batches_api_v1_courses__cid__invite_batches_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                cid: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BatchRow"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    revoke_api_v1_courses__cid__invites__batch__revoke_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                cid: number;
                batch: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RevokeOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_task_api_v1_tasks__task_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                task_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TaskOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    pause_api_v1_tasks__task_id__pause_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                task_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TaskOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    resume_api_v1_tasks__task_id__resume_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                task_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TaskOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    cancel_api_v1_tasks__task_id__cancel_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                task_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TaskOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    my_conversations_api_v1_conversations_get: {
        parameters: {
            query?: {
                mine?: number;
                course?: number | null;
                archived?: boolean;
                page?: number;
                size?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConversationPage"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_conversation_api_v1_conversations_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ConversationIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConversationView"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_conversation_api_v1_conversations__cid__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                cid: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConversationView"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_conversation_api_v1_conversations__cid__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                cid: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    patch_conversation_api_v1_conversations__cid__patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                cid: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ConversationPatch"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConversationView"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    suggestions_api_v1_conversations__cid__suggestions_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                cid: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Suggestion"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    run_code_api_v1_conversations__cid__run_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                cid: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RunIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RunOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    send_api_v1_conversations__cid__turns_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                cid: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["TurnIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TurnAccepted"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    request_exercise_api_v1_conversations__cid__exercises_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                cid: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ExerciseRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TurnAccepted"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    exercise_api_v1_exercises__eid__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                eid: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ExerciseView"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    submit_api_v1_exercises__eid__submissions_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                eid: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SubmissionIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SubmissionAccepted"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    progress_api_v1_progress_get: {
        parameters: {
            query: {
                course: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProgressOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    stream_api_v1_turns__tid__stream_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                tid: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_turn_api_v1_turns__tid__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                tid: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TurnView"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    feedback_api_v1_turns__tid__feedback_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                tid: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["FeedbackIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TurnView"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    setup_api_v1_setup_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SetupView"];
                };
            };
        };
    };
    overview_api_v1_courses__cid__insights_overview_get: {
        parameters: {
            query?: {
                /** @description 北京时间的日期，如 2026-12-10 */
                from?: string | null;
                to?: string | null;
                group?: number | null;
            };
            header?: never;
            path: {
                cid: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    misconceptions_api_v1_courses__cid__insights_misconceptions_get: {
        parameters: {
            query?: {
                group?: number | null;
            };
            header?: never;
            path: {
                cid: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    weak_sections_api_v1_courses__cid__insights_weak_sections_get: {
        parameters: {
            query?: {
                group?: number | null;
                lecture?: number | null;
            };
            header?: never;
            path: {
                cid: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    uncovered_api_v1_courses__cid__insights_uncovered_get: {
        parameters: {
            query?: {
                /** @description 北京时间的日期，如 2026-12-10 */
                from?: string | null;
                to?: string | null;
                page?: number;
                size?: number;
                group?: number | null;
            };
            header?: never;
            path: {
                cid: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    conversations_api_v1_courses__cid__conversations_get: {
        parameters: {
            query?: {
                student?: number | null;
                section?: number | null;
                rewritten?: boolean | null;
                /** @description 北京时间的日期，如 2026-12-10 */
                from?: string | null;
                to?: string | null;
                page?: number;
                size?: number;
                group?: number | null;
                lecture?: number | null;
            };
            header?: never;
            path: {
                cid: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    record_api_v1_conversations__conv_id__record_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                conv_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    process_api_v1_turns__tid__process_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                tid: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    students_api_v1_courses__cid__students_get: {
        parameters: {
            query?: {
                /** @description 北京时间的日期，如 2026-12-10 */
                from?: string | null;
                to?: string | null;
                group?: number | null;
                disabled?: boolean;
            };
            header?: never;
            path: {
                cid: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    student_api_v1_courses__cid__students__uid__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                cid: number;
                uid: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    start_audit_api_v1_turns__tid__audits_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                tid: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AuditIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_audit_api_v1_audits__aid__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                aid: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    audit_stream_api_v1_audits__aid__stream_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                aid: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_models_api_v1_models_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    create_model_api_v1_models_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ModelIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    update_model_api_v1_models__mid__patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                mid: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ModelPatch"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    ping_api_v1_models__mid__ping_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                mid: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    start_checkup_api_v1_models__mid__checkups_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                mid: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    compare_api_v1_checkups_compare_get: {
        parameters: {
            query: {
                ids: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_checkup_api_v1_checkups__kid__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                kid: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    checkup_stream_api_v1_checkups__kid__stream_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                kid: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    families_api_v1_checkups__kid__families_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                kid: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    samples_api_v1_checkups__kid__samples_get: {
        parameters: {
            query: {
                family: string;
            };
            header?: never;
            path: {
                kid: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    report_api_v1_checkups__kid__report_get: {
        parameters: {
            query?: {
                format?: string;
            };
            header?: never;
            path: {
                kid: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_config_api_v1_courses__cid__config_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                cid: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    put_config_api_v1_courses__cid__config_put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                cid: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ConfigIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    config_history_api_v1_courses__cid__config_history_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                cid: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_export_api_v1_exports_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ExportIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    recent_exports_api_v1_courses__cid__exports_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                cid: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ExportRow"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_export_api_v1_exports__eid__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                eid: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    logs_api_v1_courses__cid__logs_get: {
        parameters: {
            query?: {
                page?: number;
                size?: number;
            };
            header?: never;
            path: {
                cid: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_lectures_api_v1_courses__cid__lectures_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                cid: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LectureOut"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    upload_api_v1_courses__cid__lectures_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                cid: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "multipart/form-data": components["schemas"]["Body_upload_api_v1_courses__cid__lectures_post"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["UploadOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    enable_sample_api_v1_courses__cid__lectures_sample_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                cid: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LectureOut"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    upload_version_api_v1_lectures__lid__versions_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                lid: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "multipart/form-data": components["schemas"]["Body_upload_version_api_v1_lectures__lid__versions_post"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["UploadOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    lecture_api_v1_lectures__lid__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                lid: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LectureDetail"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_lecture_api_v1_lectures__lid__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                lid: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    patch_lecture_api_v1_lectures__lid__patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                lid: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["LecturePatch"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LectureOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    version_api_v1_lecture_versions__vid__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                vid: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VersionOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    version_stream_api_v1_lecture_versions__vid__stream_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                vid: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    retry_section_api_v1_lecture_versions__vid__sections__n__retry_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                vid: number;
                n: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RetryOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    injection_ok_api_v1_lecture_versions__vid__sections__n__injection_ok_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                vid: number;
                n: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["InjectionOk"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RetryOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    relayout_api_v1_lecture_versions__vid__layout_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                vid: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["LayoutIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["UploadOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    resplit_api_v1_lectures__lid__resplit_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                lid: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["UploadOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_review_api_v1_lecture_versions__vid__review_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                vid: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ReviewOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    start_review_api_v1_lecture_versions__vid__review_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                vid: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ReviewOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    accept_review_api_v1_lecture_versions__vid__review_accept_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                vid: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ReviewAccept"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ReviewOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    restore_review_api_v1_lecture_versions__vid__review_restore_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                vid: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ReviewOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    retry_review_api_v1_lecture_versions__vid__review_retry_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                vid: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ReviewOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    decide_proposal_api_v1_claim_proposals__pid__decide_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                pid: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ReviewDecide"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ReviewOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    revert_proposal_api_v1_claim_proposals__pid__revert_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                pid: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ReviewOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    version_file_api_v1_lecture_versions__vid__file_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                vid: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    section_api_v1_sections__sid__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                sid: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SectionOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    chunk_api_v1_chunks__chunk_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                chunk_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ChunkOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    topics_api_v1_courses__cid__topics_get: {
        parameters: {
            query?: {
                lecture?: number | null;
                status?: string | null;
            };
            header?: never;
            path: {
                cid: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TopicRow"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    topic_api_v1_topics__tid__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                tid: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TopicOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    patch_claim_api_v1_claims__iid__patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                iid: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ClaimPatch"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TopicOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    patch_misconception_api_v1_misconceptions__iid__patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                iid: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["MisconceptionPatch"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TopicOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    patch_excerpt_api_v1_excerpts__iid__patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                iid: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ExcerptPatch"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TopicOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    kb_versions_api_v1_courses__cid__kb_versions_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                cid: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["KbVersionRow"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    search_api_v1_courses__cid__search_get: {
        parameters: {
            query: {
                q: string;
                k?: number;
            };
            header?: never;
            path: {
                cid: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SearchHit"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    groups_api_v1_groups_get: {
        parameters: {
            query?: {
                course?: number | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["GroupsOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_group_api_v1_groups_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["GroupIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["GroupsOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    course_groups_api_v1_courses__cid__groups_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                cid: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["GroupsOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_course_group_api_v1_courses__cid__groups_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                cid: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["GroupIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["GroupsOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_group_api_v1_groups__gid__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                gid: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["GroupsOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    patch_group_api_v1_groups__gid__patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                gid: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["GroupPatch"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["GroupsOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_course_scope_api_v1_courses__cid__scope_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                cid: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CourseScopeOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    set_course_scope_api_v1_courses__cid__scope_put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                cid: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ScopeIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CourseScopeOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_scope_api_v1_lectures__lid__scope_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                lid: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ScopeOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    set_scope_api_v1_lectures__lid__scope_put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                lid: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ScopeIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ScopeOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
}
