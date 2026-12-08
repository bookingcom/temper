# The behaviors of Temper 0.1.0

One line for each behavior. The sources: `S<n>` is a section of the specification; `GH:<name>` is a scenario
of 9.8.5 (`scripts/e2e/`); `GL:P<n>` is one of the 44 problems of 9.8.3 (its CHANGELOG); `C<n>` is a case of
section 16 of the specification. The test is a path below `tests/`, then `::Class.method`. A line with the
status `built` fails `tests/plugin/test_behaviors.py` when its test does not exist. At the release each line is
`built`.

| Id | Behavior | Source | Test | Status |
|---|---|---|---|---|
| B001 | The CLI stops with one clear line in a folder that is not a git repository | S6.0 | unit/test_repo.py::Stops.test_a_folder_that_is_not_a_git_repository | built |
| B002 | The CLI stops when HEAD is detached | S6.0 | unit/test_repo.py::Stops.test_a_detached_head | built |
| B003 | The CLI stops when `.temper/` is a symlink, and writes nothing through it | S6.0 | unit/test_repo.py::Stops.test_temper_folder_is_a_symlink | built |
| B004 | The CLI stops in the home folder | S6.0 | unit/test_repo.py::Stops.test_the_home_folder | built |
| B005 | The CLI stops when `.temper/` holds files of 9.x, names them and gives the move command | S6.0 | unit/test_repo.py::Stops.test_files_of_temper_9 | built |
| B006 | Temper never reads or changes a file of 9.x | S6.0 | unit/test_repo.py::Stops.test_files_of_temper_9_are_not_changed | built |
| B007 | The CLI stops on a Python older than 3.9 | S6.0, S13 | unit/test_repo.py::Stops.test_python_older_than_3_9 | built |
| B008 | A start while a run is active does not start a second run | S6.0, S8 | unit/test_repo.py::Stops.test_a_run_that_is_active | built |
| B009 | The slug: lower case, the first five words, hyphens, at most 40 characters | S6.0 | unit/test_repo.py::Slug.test_lower_case_first_five_words_with_hyphens | built |
| B010 | A slug that exists gets `-2`, `-3` ... | S6.0 | unit/test_repo.py::Slug.test_a_slug_that_exists_gets_a_number | built |
| B011 | The default branch: the target of origin/HEAD, else `main`, then `master` | S6.0 | unit/test_repo.py::DefaultBranch.test_the_target_of_origin_head | built |
| B012 | `state.json` holds each field of section 7, with a timestamp for each move | S7 | unit/test_store.py::State.test_start_writes_each_field_of_the_state | built |
| B013 | A missing or broken `state.json` stops the CLI with one clear line | S7 | unit/test_store.py::State.test_a_broken_state_stops_with_one_line | built |
| B014 | A lock with no state stops the CLI with one clear line | S7, S8 | unit/test_store.py::State.test_a_lock_with_no_state_stops_with_one_line | built |
| B015 | `.temper/.gitignore` keeps the run files out of git | S7 | unit/test_store.py::State.test_gitignore_keeps_the_run_files_out_of_git | built |
| B016 | The ledger has one line for each test run, written only by the CLI that runs the command | S7 | unit/test_ledger.py::Ledger.test_a_run_is_recorded_with_its_command_exit_code_and_seconds | built |
| B017 | A project command runs with the environment of the person, with only the variables of check.env added | S12, GL:P09 | unit/test_ledger.py::Ledger.test_the_command_runs_in_the_root_with_the_environment_unchanged | built |
| B018 | `gates.json` holds each check row with pass, fail or not measured | S7 | unit/test_gates.py::Gates.test_rows_are_recorded_with_pass_fail_or_not_measured | built |
| B019 | Only a fail that the person did not accept blocks; a row that did not run is not a fail | S12 | unit/test_gates.py::Gates.test_only_a_fail_that_is_not_accepted_blocks | built |
| B020 | The config has five keys, in the form of section 8, with the defaults of section 8 | S8 | unit/test_config.py::Parse.test_each_form_of_the_five_keys | built |
| B021 | An unknown key or a value of the wrong form stops the CLI with one clear line | S8 | unit/test_config.py::Parse.test_an_unknown_key | built |
| B022 | `check.commands.test` of the config is the test command of the run | S6.1, S8 | unit/test_config.py::Load.test_start_keeps_the_test_command_of_the_config | built |
| B023 | The CLI finds a word only when it is the first word and nothing follows it | S8 | unit/test_words.py::StartOutput.test_a_word_with_text_after_it_is_a_request | built |
| B024 | `status`: the stage, the question that waits (also after Stop), the last summary | S8, S6.9 | unit/test_words.py::StatusAndReport.test_status_at_a_question_shows_its_id_and_the_last_summary | built |
| B025 | `report` during a run: what the report holds so far | S8 | unit/test_words.py::StatusAndReport.test_report_so_far_has_the_request_route_stage_answers_and_times | built |
| B026 | `report` with no run: the newest `report.md`, or one line | S8 | unit/test_words.py::StartOutput.test_report_with_no_run_prints_the_newest_report | built |
| B027 | `status` and `report` change nothing | S8 | unit/test_words.py::StatusAndReport.test_status_and_report_change_nothing | built |
| B028 | `next` gives the same action until its `agent-done` or `answer` arrives | S4 | unit/test_cli.py::IntentRun.test_next_gives_the_same_action_until_agent_done | built |
| B029 | `start` prints the first action as `next` does | S4 | unit/test_words.py::StartOutput.test_a_request_prints_the_first_action_as_next_does | built |
| B030 | Typed text goes on standard input, never on a command line, and is kept as typed | S4 | e2e/test_start_run.py::StartRun.test_more_then_change_with_typed_text | built |
| B031 | "More" makes the second menu with the same id | S4 | unit/test_cli.py::IntentRun.test_more_gives_the_second_menu_with_the_same_id | built |
| B032 | Typed text that names an option counts as that option | S4, C16.1 | unit/test_cli.py::IntentRun.test_typed_text_that_names_an_option_counts_as_that_option | built |
| B033 | Other typed text at an approval counts as Change | S4, C16.1, GL:P33 | e2e/test_start_run.py::StartRun.test_typed_text_at_the_approval_counts_as_change | built |
| B034 | Other typed text at a question that is not an approval: the question is asked again | S4 | unit/test_cli.py::IntentRun.test_wrong_id_or_number_changes_nothing | built |
| B035 | `agent-done intent` needs `intent.md` with each section | S4 | unit/test_cli.py::IntentRun.test_agent_done_refuses_a_missing_section | built |
| B036 | Missing form: one more start with the reason, then the question `agent-failed` | S4 | unit/test_cli.py::IntentRun.test_two_missing_documents_ask_agent_failed | built |
| B037 | A document that fails its checks starts its agent one more time, then `agent-failed` | S4 | e2e/test_intent_run.py::Intent.test_a_failed_check_of_a_document | built |
| B038 | The person never gets an approval for a document that fails its checks | S4 | e2e/test_intent_run.py::Intent.test_no_approval_for_a_failing_document | built |
| B039 | A start line before each agent, with the stage and the model | S5 | unit/test_cli.py::IntentRun.test_first_action_is_the_intent_agent_with_its_start_line | built |
| B040 | A summary with five parts after each stage | S5 | unit/test_cli.py::IntentRun.test_summary_and_approval_question | built |
| B041 | The summary box has short rule lines that a model copies correctly | S5 | e2e/test_start_run.py::StartRun.test_the_summary_box_has_short_rule_lines | built |
| B135 | One pair of quotes around the whole request is removed | S4 | unit/test_words.py::StartOutput.test_one_pair_of_quotes_around_the_whole_text_is_removed | built |
| B136 | The agents read other repositories with a code search tool of the host, and only read | S6.2 | e2e/test_intent_run.py::Intent.test_other_repositories_section | built |
| B137 | "Other repositories" with no tool connected says so, and is not a fail | S6.2 | unit/test_intent.py::IntentChecks.test_no_search_tool_is_not_a_fail | built |
| B138 | The lines `missing` of the section "Sources" of `plan.md` are the row "Missing" of the summary of Plan, with no question and no check | S6.3 | e2e/test_plan_run.py::Plan.test_sources_in_the_summary | built |
| B139 | The open questions are asked together, one tab each, at most four; a typed answer in a tab is the answer | S4, S6.2 | e2e/test_intent_run.py::Intent.test_a_typed_answer_in_a_tab_is_the_answer | built |
| B140 | "Share it": the main conversation makes an HTML page outside the project, then asks how to share it | S4, S7 | plugin/test_pages.py::CommandPage.test_share_makes_a_page_outside_the_project_then_asks_how | built |
| B141 | The Intent summary shows the words of each criterion and how it is proved, and says what the baseline is | S5, S6.2 | unit/test_cli.py::IntentRun.test_summary_and_approval_question | built |
| B142 | `intent.md` has the sections of 6.2: Problem with an example, Users, Scope, criteria with a source, Decisions | S6.2 | unit/test_intent.py::IntentChecks.test_a_missing_section_fails | built |
| B143 | The CLI moves each answered question, with its answer, from Open questions to Decisions | S6.2 | unit/test_intent.py::OpenQuestions.test_the_cli_moves_the_question_and_its_answer_to_decisions | built |
| B144 | A validation is a test level (unit, integration, end-to-end) or "by hand" with a reason | S6.2 | unit/test_intent.py::IntentChecks.test_by_hand_needs_a_reason | built |
| B145 | After the answers, the intent agent starts again to make each section follow the decisions, with no new question | S6.2 | e2e/test_intent_run.py::Intent.test_the_agent_updates_the_document_after_the_answers | built |
| B146 | "Share it": the CLI gives a copy with no Complexity and the path of the page, and prints the path after it | S4, S7 | unit/test_cli.py::IntentRun.test_share_then_the_same_question | built |
| B147 | "Share it" asks the question `share` (Publish it, then typed where / Keep the file); the action carries where | S7 | unit/test_cli.py::IntentRun.test_publish_it_takes_where_as_typed_text | built |
| B148 | Typed "Share it <where>" at an approval shares at once; typed text at `share` is where | S4 | unit/test_cli.py::IntentRun.test_typed_share_it_at_the_approval_shares_at_once | built |
| B149 | Approval 2 has Share it and More -> Change the plan / Grill me / Teach me / Stop; typed text counts as Change | S6.3, S4 | e2e/test_plan_run.py::Plan.test_change_the_plan | built |
| B150 | The approval of the plan makes the branch, lifts the write hold and installs the commit gate | S6.3, S12 | e2e/test_plan_run.py::Plan.test_no_file_changes_before_the_click | built |
| B151 | A plan that fails its checks starts the plan agent one more time with the failed rows, then `agent-failed` | S4, S6.3 | e2e/test_plan_run.py::Plan.test_a_failing_plan_goes_back_to_its_agent | built |
| B152 | A summary comes alone with the action show, one time; then its question, short, with no summary | S4 | unit/test_cli.py::IntentRun.test_summary_and_approval_question | built |
| B153 | The CLI draws the flow of the plan: rows Flow, Proves, Design and After in the summary, and ASCII and Mermaid with the tasks in `plan.md` | S6.3 | e2e/test_plan_run.py::Plan.test_the_overview_in_plan_md | built |
| B154 | The hook denies a question whose words are not those of the CLI, and gives the exact question | S12 | unit/test_guard_hold.py::Words.test_a_changed_question_or_label_is_denied_with_the_exact_question | built |
| B155 | A summary after each group of Build; after the last group, the box of the group and then the box of Build, in one `show` | S5, S6.4 | e2e/test_build_run.py::Build.test_summaries | built |
| B156 | A failed group check or a changed acceptance test is a `fail` row of the group in `gates.json` | S6.4, S15 | e2e/test_build_run.py::Build.test_fail_rows_of_a_group | built |
| B042 | The model writes the line `[temper show]`; the hook shows `show` character for character in its place | S5, S12 | unit/test_show_text.py::ShowText.test_the_marker_shows_the_text | built |
| B043 | A question has two to four options; the first repairs the cause; an option that cannot work is not offered | S5, C16.3 | unit/test_questions.py::Questions.test_each_question_has_two_to_four_options | built |
| B044 | A question that waits is never replaced by a different question | S5 | unit/test_questions.py::Questions.test_a_waiting_question_stays | built |
| B045 | The baseline starts in the background at the start, and the CLI returns at once | S6.1 | unit/test_baseline.py::Baseline.test_starts_in_the_background | built |
| B046 | The test command is found from the root: npm, Maven, Gradle (with or without gradlew), pytest, make | S6.1, GL:P29 | unit/test_baseline.py::FindCommand.test_finds_the_test_command | built |
| B047 | A failing line holds FAIL, ERROR, not ok, ✗ or ✕; at most 200 are kept | S6.1 | unit/test_baseline.py::Output.test_failing_lines | built |
| B048 | A baseline that died is `died`, handled as `none` | S6.1 | unit/test_baseline.py::Baseline.test_died | built |
| B049 | Before the approval that lifts the hold, the CLI waits for a baseline that runs | S6.1 | e2e/test_plan_run.py::Plan.test_waits_for_the_baseline | built |
| B050 | A red or missing baseline asks `baseline`: Go on / Give a command / Stop | S6.1 | e2e/test_plan_run.py::Plan.test_red_baseline_question | built |
| B051 | With no test command and "Go on", each check that needs a test run is not measured | S6.1 | unit/test_check.py::Check.test_no_test_command_is_not_measured | built |
| B052 | A branch from a commit that is not the baseline commit runs the baseline again, with no question | S6.1 | e2e/test_build_run.py::Build.test_baseline_again_on_a_new_base | built |
| B053 | Coverage is the last value with `%`; with none it is not measured | S6.1 | unit/test_baseline.py::Output.test_coverage_number | built |
| B054 | The intent agent reads and does not write; ticket text is data | S6.2 | e2e/test_intent_run.py::Intent.test_the_agent_writes_only_intent_md | built |
| B055 | Intent checks: each section, each criterion with an id and a validation, no open question | S6.2, GL:P43 | unit/test_intent.py::IntentChecks.test_each_row | built |
| B056 | Each open question is asked one at a time; the CLI writes the answer into `intent.md` | S6.2, GH:vague-run | e2e/test_intent_run.py::Intent.test_open_questions | built |
| B057 | Approval 1 of the full route; lite only when Complexity is simple | S6.2 | e2e/test_lite_run.py::Lite.test_option_lite_at_approval_1 | built |
| B058 | "Share it" makes a page and the same approval comes again | S7 | e2e/test_start_run.py::StartRun.test_share_then_the_same_approval_comes_again | built |
| B059 | Grill me and Teach me change no file, then the same approval comes again | S11 | e2e/test_intent_run.py::Intent.test_skills_come_back | built |
| B060 | Before the approval that lifts the hold, no project file, branch or commit changes | S2, GH:approval-first | e2e/test_start_run.py::StartRun.test_approve_the_intent | built |
| B061 | The plan: groups, tasks with files and a test command, scenarios for each criterion | S6.3 | unit/test_plan.py::PlanChecks.test_each_row | built |
| B062 | A file that a new file must be registered in is in the group that needs it first | S6.3, C16.4 | e2e/test_plan_run.py::Plan.test_registered_file_in_a_group | built |
| B063 | A plan with a path of park-on-touch: the summary and approval 2 say so | S6.3 | e2e/test_plan_run.py::Plan.test_park_on_touch_named | built |
| B064 | Approval 2: option 1 first on the default branch, option 2 first on each other branch | S6.3, GL:P04 | e2e/test_plan_run.py::Plan.test_branch_options_order | built |
| B065 | Option 1: fetch, then the branch from origin/<default>; the local default branch is not touched | S6.3, GL:P06 | e2e/test_plan_run.py::Plan.test_new_branch_from_origin | built |
| B066 | With no origin or a failed fetch, the branch starts from the local default branch, and the summary says so | S6.3, GL:P05 | e2e/test_plan_run.py::Plan.test_no_origin | built |
| B067 | `feature/<slug>` that exists gives `-2` | S6.3, GH:branch-clash | e2e/test_plan_run.py::Plan.test_branch_that_exists | built |
| B068 | Option 1 is not offered with uncommitted changes to tracked files, and the question says why | S6.3 | e2e/test_plan_run.py::Plan.test_dirty_tree | built |
| B069 | The plan again after Build started: no branch options; the hold stays off | S6.3 | e2e/test_build_wrong.py::BuildWrong.test_the_plan_again | built |
| B070 | The acceptance agent reads only the intent and makes new files only | S6.4, GL:P28 | e2e/test_build_run.py::Build.test_acceptance_new_files_only | built |
| B071 | `acceptance record`: red is normal; `already true` asks nothing and the summary shows it | S6.4 | e2e/test_build_run.py::Build.test_acceptance_record | built |
| B072 | Acceptance files move into `.temper/acceptance/` and come back when their group starts | S6.4 | e2e/test_build_run.py::Build.test_acceptance_files_move | built |
| B073 | A change to an acceptance test file fails the Build check | S6.4 | unit/test_build.py::BuildChecks.test_acceptance_changed | built |
| B074 | One agent start for each task, with task red then task green in the ledger | S6.4, GL:P13 | e2e/test_build_run.py::Build.test_one_start_for_each_task | built |
| B075 | The end of a group: the group check, the due acceptance tests, then one commit | S6.4 | e2e/test_build_run.py::Build.test_group_commit | built |
| B076 | The CLI's commits run the hooks of the person; a refusal is a failed step with the output | S12, GL:P02 | e2e/test_build_wrong.py::BuildWrong.test_hook_refuses | built |
| B077 | A file of a different group: restored, the task runs again, question A only if it fails again | S6.4, C16.1 | e2e/test_build_wrong.py::BuildWrong.test_file_of_other_group | built |
| B078 | A file in no group: question B with Allow / Remove / Change the plan / Stop | S6.4, C16.4, GL:P21 | e2e/test_build_wrong.py::BuildWrong.test_file_in_no_group | built |
| B079 | Files that the person changed before a task are not the task's change | S6.4, GL:P36 | e2e/test_build_wrong.py::BuildWrong.test_files_changed_before | built |
| B080 | A path that git ignores is never compared and never committed | S6.4, GL:P10 | e2e/test_build_wrong.py::BuildWrong.test_ignored_path | built |
| B081 | "Allow" holds for the rest of the run; not for an acceptance file or a park-on-touch path | S6.4 | e2e/test_build_wrong.py::BuildWrong.test_allow_holds | built |
| B082 | A failed step gets one repair by rule, then `build-failed` | S6.4, GL:P19 | e2e/test_build_wrong.py::BuildWrong.test_one_repair_then_question | built |
| B083 | On a park-on-touch path there is no repair by rule | S6.4 | e2e/test_build_wrong.py::BuildWrong.test_park_on_touch_no_repair | built |
| B084 | A failure never removes code that is done | S6.4, GL:P15 | e2e/test_build_wrong.py::BuildWrong.test_failure_keeps_code | built |
| B085 | A later start that passes on earlier work makes the task done | S6.4, C16.3 | e2e/test_build_wrong.py::BuildWrong.test_later_start_passes | built |
| B086 | A first start that passes at task red: "Accept the task as done" comes first after the repair | S6.4, GH:covered-and-manual | e2e/test_build_wrong.py::BuildWrong.test_first_start_passes | built |
| B087 | Change the plan after Build: finished groups stay; a same task keeps its red run | S6.4, GL:P23 | e2e/test_build_wrong.py::BuildWrong.test_change_plan_keeps_done | built |
| B088 | The CLI reads the run state from `state.json` only, never from the git log | S7, C16.2 | e2e/test_cases.py::Cases.test_case_2_after_a_loop_back_to_plan | built |
| B089 | Case 1 of section 16: a task that changed a file of a different group goes on; a typed "allow" counts | S16, C16.1 | e2e/test_cases.py::Cases.test_case_1_a_file_of_a_different_task | built |
| B157 | Case 3 of section 16: a task that runs again after its test passed on earlier work is done, with no question | S16, C16.3 | e2e/test_cases.py::Cases.test_case_3_a_task_that_runs_again | built |
| B158 | Case 4 of section 16: rows in two list files of no group: question B names both, and Allow commits them | S16, C16.4 | e2e/test_cases.py::Cases.test_case_4_rows_in_two_list_files | built |
| B159 | The show of an agent is only its start line; boxes and approval lines come before it with the action show | S4 | e2e/test_build_run.py::Build.test_the_show_of_an_agent_is_its_start_line | built |
| B090 | Review gets the list of changed files and writes `review.json` | S6.5 | e2e/test_review_run.py::Review.test_review_json | built |
| B091 | Review checks: each changed file read, each criterion has an entry | S6.5, GH:full-run | unit/test_review.py::ReviewChecks.test_each_row | built |
| B092 | A criterion with `false` becomes a finding at the level high | S6.5 | unit/test_review.py::ReviewChecks.test_false_is_high | built |
| B093 | A finding number never changes; a later Review answers each kept finding | S6.5 | unit/test_review.py::ReviewChecks.test_numbers_stay | built |
| B094 | `findings`: the person sees each finding before its repair | S6.7, GH:repair-finding | e2e/test_review_run.py::Review.test_findings_first | built |
| B095 | Repair: one start with each open finding, then `fix(<slug>): repair <n>`, then the checks again | S6.7, GH:fix-breaks-suite | e2e/test_review_run.py::Review.test_repair | built |
| B096 | Accept a finding: by option or by number, with a typed reason, in the summary and the report | S6.7 | e2e/test_review_run.py::Review.test_accept | built |
| B097 | Findings below the blocking level only: Repair / Go on / Stop; Go on leaves them open, in the summary and the report | S6.7 | e2e/test_review_run.py::Review.test_low_finding | built |
| B098 | Check runs each command that is set; a command that is not set is not measured | S6.6 | unit/test_check.py::Check.test_commands | built |
| B099 | With a red baseline, `test` passes when each failing line was a failing line of the baseline | S6.6 | unit/test_check.py::Check.test_red_baseline_compare | built |
| B100 | Coverage passes when it is not below the baseline | S6.6 | unit/test_check.py::Check.test_coverage | built |
| B160 | A failed command of Check is a finding: the question `findings` asks first, with Repair and Accept | S6.6, S6.7 | e2e/test_check_run.py::Check.test_failed_command_asks_first | built |
| B161 | After a repair, Review and Check run again; a command that passes now sets its finding to repaired | S6.7 | e2e/test_check_run.py::Check.test_repair_of_a_failed_command | built |
| B101 | `report.md` holds each part of 6.8, with the time worked and the time waited | S6.8 | e2e/test_finish.py::Finish.test_report | built |
| B102 | Finish makes the record commit; the run ends and the lock goes | S6.8, GL:P32 | e2e/test_finish.py::Finish.test_finish | built |
| B103 | Finish and push is not offered with no origin; a failed push asks with the same id | S6.8 | e2e/test_finish.py::Finish.test_push_that_fails | built |
| B104 | Change at approval 3: one more task, `fix(<slug>): change <n>`, the checks again | S6.8, GH:small-change | e2e/test_finish.py::Finish.test_change | built |
| B162 | Approval 3: the question has the path of report.md and the summary of Check; report.md is printed after Finish; More gives Teach me and Stop, and Stop continues at approval 3 | S6.8, S4 | e2e/test_finish.py::Finish.test_teach_me_and_stop | built |
| B163 | Finish and push: the record commit, then `git push -u origin <branch>`; the summary of Finish shows the output of git | S6.8 | e2e/test_finish.py::Finish.test_finish_and_push | built |
| B164 | At approval 3, typed text that names no option counts as Change | S4, S6.8 | e2e/test_finish.py::Finish.test_typed_text_is_change | built |
| B165 | A change that breaks an acceptance test is a line of the question `findings`, after change <n> | S6.7, S6.8 | e2e/test_finish.py::Finish.test_change_that_fails_a_build_check | built |
| B166 | The review prompt names the acceptance test files and the rule: an overlap with task tests is no finding, and no finding asks to change them | S6.5 | e2e/test_review_run.py::Review.test_acceptance_files_named_to_review | built |
| B167 | A finding on an acceptance test file gets no Repair; with other findings, Repair takes only those | S6.7 | e2e/test_review_run.py::Review.test_repair_takes_only_the_findings_it_can_change | built |
| B168 | A repair that changes no file: no Review again, the question says so, and Repair is not offered again for those findings | S6.7, S5 | e2e/test_review_run.py::Review.test_a_repair_that_changes_no_file | built |
| B169 | After a repair or a change: the acceptance tests and the test command of the run; a failure gets one more start by rule; Check does not run a green test command again on the same commit | S6.7, S6.6 | e2e/test_review_run.py::Review.test_tests_after_a_repair | built |
| B170 | The summary of Finish has the rows Flow and Report; the terminal does not print the whole report; the report has the flow, the criteria with no duplicate proof lines, and the commits in order with their titles | S6.8 | e2e/test_finish.py::Finish.test_report | built |
| B172 | `intent.md` has Complexity (`simple` or `not simple`) with a line `Why:`; the check needs both; the summary of Intent shows it and what it means for the run | S6.2 | unit/test_intent.py::IntentChecks.test_complexity_needs_its_word_and_why | built |
| B105 | Stop saves the run; `/temper:temper` with no text continues at the same question | S6.9, GH:save-and-resume | e2e/test_start_run.py::StartRun.test_stop_then_continue_at_the_same_question | built |
| B106 | `abandon` puts back each acceptance file, removes the state and the lock, and nothing else | S6.9 | e2e/test_build_run.py::Build.test_abandon_puts_back_the_acceptance_files | built |
| B107 | A stopped run before the approval keeps the write hold, and the deny names `abandon` | S6.9 | unit/test_guard_hold.py::Hold.test_deny_names_abandon | built |
| B108 | `second-start`: Continue / Abandon it and start the new one / Stop | S8 | unit/test_abandon.py::SecondStart.test_second_start | built |
| B109 | The lite route: Intent, approval 1 with branches, acceptance, one task, Review, Check, approval 3 | S9, GL:P40 | e2e/test_lite_run.py::Lite.test_lite_run | built |
| B110 | Lite: T1 is the set of acceptance tests; each `already true` means no agent start | S9 | e2e/test_lite_run.py::Lite.test_already_true | built |
| B111 | Lite limits: at most 10 non-test files and no park-on-touch path, else `lite-limit` | S9 | e2e/test_lite_run.py::Lite.test_lite_limit_then_make_a_plan | built |
| B112 | Make a plan from lite: each changed path in one group; red at task red is "done before the plan" | S9 | e2e/test_lite_run.py::Lite.test_lite_limit_then_make_a_plan | built |
| B113 | A summary counts the stages of its route | S9 | unit/test_terminal.py::Terminal.test_stage_count | built |
| B114 | The bug run: rca, approval 1 lifts the hold, one test then the fix, one commit on fix/<slug> | S10, GH:fix | e2e/test_fix_run.py::Fix.test_bug_run | built |
| B115 | The bug run does not ask about a red baseline | S10 | e2e/test_fix_run.py::Fix.test_red_baseline_recorded | built |
| B116 | The write hold denies a project file write before the approval, and only denies or says nothing | S12 | unit/test_guard_hold.py::Hold.test_denies_a_project_file | built |
| B117 | The write hold says nothing with no active run, and fails open on each error | S12 | unit/test_guard_hold.py::Hold.test_fails_open_on_a_broken_state | built |
| B118 | The commit gate refuses a commit on the run's branch while a fail is not accepted | S12, GH:hook-scope | unit/test_gate_hook.py::GateHook.test_refuses_on_fail | built |
| B119 | The commit gate lets the CLI's commits through, and does nothing on other branches | S12, GH:hook-scope | unit/test_gate_hook.py::GateHook.test_other_branch | built |
| B120 | The installer works when the repository has hooks of its own, and never writes over one | S12, GL:P01 | unit/test_install.py::Install.test_existing_hook | built |
| B121 | `init --remove` takes back exactly what it set | S12 | unit/test_install.py::Install.test_remove | built |
| B122 | The CLI makes no network call; fetch and push only after an approval | S12 | unit/test_rules_cli.py::Rules.test_no_network | built |
| B123 | The files and the texts of `plugin/` obey the rules of section 13 | S13 | plugin/test_rules.py::PluginFiles.test_each_file_has_an_allowed_extension | built |
| B124 | The limits of section 14 hold | S14 | plugin/test_limits.py::Limits.test_files_in_plugin | built |
| B125 | No internal word in a file of the repository | S13 | plugin/test_rules.py::Texts.test_no_internal_word_in_the_repository | built |
| B126 | The CLI is Python 3.9, standard library only | S13 | plugin/test_rules.py::Python.test_no_syntax_newer_than_3_9 | built |
| B127 | The sample project exists in Python, Maven and Gradle, and its tests pass | S15 | e2e/test_samples.py::Samples.test_maven | built |
| B128 | Each line of this file with the status built has a test that exists | S15 | plugin/test_behaviors.py::Behaviors.test_each_built_line_has_a_test | built |
| B129 | A clean feature run asks exactly the three approvals | S1, GH:two-dialogs | e2e/test_finish.py::Finish.test_three_approvals_only | built |
| B130 | A clean bug run asks exactly two approvals | S1, GH:fix-two | e2e/test_fix_run.py::Fix.test_two_approvals_only | built |
| B131 | A failed check of a group (it runs the tests of the scenarios) names the group, the command and the exit code | S6.4, GH:failing-scenario | e2e/test_build_wrong.py::BuildWrong.test_group_check_fails | built |
| B132 | The summary shows the model that the agent file names | S3, GL:P38 | unit/test_cli.py::IntentRun.test_summary_and_approval_question | built |
| B133 | Each repair names the criterion or the finding that it serves | S6.7, GL:P44 | e2e/test_review_run.py::Review.test_repair_names_finding | built |
| B134 | A check command of a group is a part of the plan check, and a failed one is a failed step with one repair | S6.3, GL:P25, GH:plan-command-fails | e2e/test_build_wrong.py::BuildWrong.test_group_check_fails | built |
| B173 | An agent names a file of another group with task need: question A comes at once, with its reason | S6.4 | e2e/test_build_smooth.py::BuildSmooth.test_need_asks_question_a_at_once | built |
| B174 | An agent that stops gives its reason with task stop; build-failed shows it; with no changed file there is no repair by rule | S6.4 | e2e/test_build_smooth.py::BuildSmooth.test_stop_with_no_change_asks_at_once | built |
| B175 | A repair that fails with the same reason: the question says so, and Change the plan comes before Repair again | S6.4 | e2e/test_build_smooth.py::BuildSmooth.test_the_same_failure_puts_change_the_plan_first | built |
| B176 | A guard task of the plan has one task guard run that must pass, and no red run | S6.3, S6.4 | e2e/test_build_smooth.py::BuildSmooth.test_a_guard_task | built |
| B177 | A red run that fails the same way as a failed baseline is not a red | S6.1 | e2e/test_build_smooth.py::BuildSmooth.test_a_red_that_fails_as_the_baseline | built |
| B178 | The variables of check.env reach each test run of the CLI | S8 | e2e/test_build_smooth.py::Env.test_check_env_reaches_the_task_runs | built |
| B179 | The note of a group repair does not go to the first task of the next group | S6.4 | e2e/test_build_smooth.py::BuildSmooth.test_the_note_of_a_group_repair_does_not_go_to_the_next_group | built |
| B180 | The bug run asks the question baseline when no test command is found; a red result after a typed command is not asked | S10 | e2e/test_fix_run.py::NoTests.test_the_question_baseline_comes | built |
| B181 | A check of rca.md that fails starts the rca agent one more time with the failed rows | S4, S10 | e2e/test_fix_run.py::Fix.test_a_failing_rca_goes_back_to_its_agent | built |
| B182 | The bug run: one repair by rule, then build-failed with Repair again / Stop | S10 | e2e/test_fix_run.py::Fix.test_a_repair_by_rule_then_build_failed | built |
| B183 | Review of the bug run judges the fix against rca.md, with no criteria | S10 | e2e/test_fix_run.py::Fix.test_review_judges_against_rca | built |
| B184 | /temper:fix is the page of /temper:temper with start --fix; with no text it continues the saved run | S8, S10 | plugin/test_pages.py::FixPage.test_the_rest_is_the_page_of_temper | built |
| B185 | The new branch has the first ticket key of the request (ABC-123, or 123 for #123), and the key leaves the slug | S6.3 | e2e/test_plan_run.py::Plan.test_a_ticket_key_names_the_branch | built |
| B186 | `branch: <name>` at the approval that lifts the hold: the name is checked, then the approval comes again with it | S6.3 | e2e/test_plan_run.py::Plan.test_a_typed_branch_name | built |
| B187 | "Write the test again": the acceptance agent writes the acceptance test file again; the CLI commits it as a repair, and Review reads it | S4, S6.7 | e2e/test_review_run.py::Review.test_write_the_test_again | built |
| B188 | "Write the test again" fails when the file did not change, and asks agent-failed after two times | S4, S6.7 | e2e/test_review_run.py::Review.test_write_again_must_change_the_test | built |
| B189 | A failed test that comes from a finding on an acceptance test file gets no Repair, and one Accept of the finding covers it | S6.7 | e2e/test_review_run.py::Review.test_one_accept_covers_the_effects | built |
| B190 | An accept reason that is only the label of an option is refused, and the question waits | S6.7 | e2e/test_review_run.py::Review.test_a_reason_that_names_an_option_is_refused | built |
| B191 | The start by rule after the tests failed says "again: the tests failed after it" | S6.7 | e2e/test_review_run.py::Review.test_tests_after_a_repair | built |
| B192 | An accepted failed test command is named at approval 3 and in the summary of Finish | S6.8 | e2e/test_check_run.py::Check.test_a_red_suite_is_named_at_approval_3 | built |
| B193 | Make a plan from lite ends the time of Build; the plan and the wait of the person are not in it | S6.8, S9 | unit/test_lite.py::Limits.test_make_a_plan_ends_the_time_of_build | built |
| B194 | The row Review of the flow counts only the findings of Review, not those of Check | S6.8 | e2e/test_check_run.py::Check.test_a_red_suite_is_named_at_approval_3 | built |
| B195 | The CLI reads the model of each agent from its agent file; an agent file with no model gives `agent: <name>` with no brackets | S3, S17 | unit/test_catalog.py::Catalog.test_no_model_prints_the_name_with_no_brackets | built |
| B196 | The main conversation prints only what Temper gives it; during a run the hook shows its other text in italics with the prefix `Claude:` | S4, S12 | unit/test_show_text.py::ShowText.test_other_text_in_a_run_shows_with_the_prefix_claude | built |
| B197 | The intent agent puts a text that the request gives into a criterion as it is (no capital letter or full stop added) | S6.2 | plugin/test_pages.py::Agents.test_the_intent_agent_keeps_the_words_of_the_request | built |
| B198 | A repair changes only what each finding names and keeps the style of the code; a repair of a low finding makes no new finding of the same kind | S6.7 | plugin/test_pages.py::Agents.test_a_repair_keeps_the_style_of_the_code | built |
| B199 | The seven packs are there, each with its stages and the level of a finding for Review | S11 | unit/test_packs.py::Packs.test_the_seven_packs_are_there | built |
| B200 | The two READMEs, docs/flow.md, docs/getting-started.md and the page give the same install, each agent with its model, each pack, each question, each word and each config key | S13 | plugin/test_docs.py::Docs.test_the_flow_names_each_question_and_each_stage | built |
| B201 | Each agent brief is tuned with the faults of the saved runs: no criterion for a result that is true already, no task test that reads git, no finding on an older line or twice for one criterion, no request to change an acceptance test, a change does only what the person asks | S6.2, S6.3, S6.5, S6.8 | plugin/test_pages.py::Agents.test_the_briefs_are_tuned_with_the_saved_runs | built |
| B202 | The four workflows: quality (one required job that needs the tests on Ubuntu and macOS and on Python 3.9, a secret scan and the check for internal words), release on a tag, release-bump by hand, pages from docs/ | S13, S18 | plugin/test_workflows.py::Workflows.test_quality_has_one_required_job_that_needs_the_others | built |
| B203 | The flow of Finish gives each stage the same time as its summary | S6.8 | unit/test_finish_flow.py::Flow.test_a_stage_has_the_time_of_its_summary_not_only_of_its_agents | built |
| B204 | intent.md has a Summary (what, who, why, how, done when), a header that the CLI writes (Created, Author, Ticket, Status accepted at approval 1), blocking and deferred questions (only blocking ones are asked), Business Outcome, Source Traceability, and the checks each criterion has a Why and each user has a chain | S6.2 | unit/test_intent.py::OpenQuestions.test_only_a_blocking_question_is_asked | built |
| B205 | A repair agent that cannot repair calls task stop R<n> with its reason, and the question findings shows it; a proposed criterion is optional (CLI check); the intent header keeps no placeholder date; the lite route keeps the status accepted | S4, S6.2, S6.7 | e2e/test_review_run.py::Review.test_a_repair_agent_that_stops_gives_its_reason | built |
| B206 | The slug has no ticket key and no word of a URL; a request that is only a URL takes its slug from the title of intent.md after approval 1; the scope of each commit is the ticket key, else the slug | S6.0 | e2e/test_lite_run.py::Lite.test_a_ticket_key_is_the_scope_of_each_commit | built |
| B207 | The record commit adds the documents with git add -f; a refused record commit names the line of git with error: or fatal:, the report does not say finished, and the next question offers Finish with no record commit / Stop | S6.8 | e2e/test_finish.py::Finish.test_a_record_commit_that_a_hook_refuses | built |
| B208 | A [by hand] criterion with test_proves_it false is not a finding; the summary of Review and approval 3 list it as a check for the person | S6.5 | unit/test_review.py::ReviewChecks.test_by_hand_is_not_a_finding | built |
| B209 | When the example of the intent has an end result, one criterion states it, and its acceptance test and its scenario go through the code path that gives it | S6.2, S6.3 | plugin/test_pages.py::Agents.test_the_end_result_goes_through_the_real_code_path | built |
| B210 | For pom.xml the test command is mvn -q verify with the failsafe plugin, else mvn -q test; the summary of Check names the integration tests that mvn -q test does not run | S6.1, S5 | unit/test_baseline.py::FindCommand.test_maven_with_failsafe_runs_verify | built |
| B211 | A red run that passed before a red run that failed is named red passed first, then failed in the summary of Build and in the report | S6.4 | e2e/test_build_run.py::Build.test_a_red_that_passed_first_is_named | built |
| B212 | The title of a repair is the claim of the first finding with a file, at the highest level, else repair <n>: <count> findings; a finding whose part of the intent is out of scope stays open and only Accept closes it | S6.7 | unit/test_review.py::ReviewChecks.test_the_title_of_a_repair | built |
| B213 | A build agent changes a file that is in no group when its work needs it, and question B comes after it; task need for such a file says so | S6.4 | e2e/test_build_smooth.py::BuildSmooth.test_need_for_a_file_in_no_group_says_change_it_now | built |
| B214 | intent.md names its entry points (name, file, new or existing); the plan uses them (a new one is in a group), and the acceptance tests call only them | S6.2, S6.3 | unit/test_intent.py::OpenQuestions.test_the_entry_points | built |
| B215 | A kept finding that is still open after a repair has the reason of Review; the next repair and the question show it; after 2 repairs that left a finding open, Repair is not offered for it | S6.5, S6.7 | e2e/test_review_run.py::Review.test_two_repairs_that_leave_a_finding_open | built |
| B216 | The time of a stage leaves out each wait for an answer (a Stop does not end the wait); the Flow of Finish ends with a line Total | S6.8 | unit/test_finish_flow.py::Flow.test_a_stage_leaves_out_the_waits_for_an_answer | built |
| B217 | A task that deletes files has a line Removes: each such file is a file of the task, and a guard task has none | S6.3 | unit/test_plan.py::Removes.test_a_guard_task_removes_nothing | built |
| B218 | An acceptance test that names a file that the plan removes fails the form check of agent-done acceptance | S6.4, S4 | unit/test_acceptance.py::NamesRemoved.test_a_name_as_a_whole_word | built |
| B219 | The first Review has a list scope, one entry for each part of In scope; a part that is not done is a finding at the level high | S6.5 | unit/test_review.py::ScopeAndTitle.test_an_item_that_is_not_done_is_a_high_finding | built |
| B220 | A finding has a title of at most 50 characters; the repair commit uses it, with (+ k more) when it fits in 72 characters | S6.5, S6.7 | unit/test_review.py::ScopeAndTitle.test_the_repair_title_uses_the_title | built |
| B221 | A finding on an acceptance test file is never out of scope: the question offers Write the test again | S6.7 | unit/test_review.py::ScopeAndTitle.test_a_finding_on_an_acceptance_test_is_not_out_of_scope | built |
| B222 | Each blocking intent question has the option Not known yet: the run takes the first answer, and Finish lists it to confirm before the merge | S6.2, S6.8 | e2e/test_intent_run.py::Intent.test_not_known_yet | built |
| B223 | A project that ignores .temper/ gets no record commit; the documents stay in .temper/specs/<slug>/ | S6.8 | unit/test_repo.py::Ignored.test_a_path_that_git_ignores | built |
| B224 | After a push, the row Push has only where it went and the links of the remote; Next gives the merge request link | S6.8 | unit/test_finish_flow.py::Push.test_the_lines_of_a_push | built |
| B225 | Only a failed check row can be accepted | S12 | unit/test_gates.py::AcceptOnlyAFail.test_a_pass_stays_not_accepted | built |
| B226 | Finish writes merge-request.md (not committed) from the documents of the run; report.md and the row Next name it | S6.8 | e2e/test_finish.py::Finish.test_the_text_of_the_merge_request | built |
| B227 | Stacked merge requests: after Finish and push, a run with two or more groups can push one branch for each group, each part on top of the one before; the person opens each request | S6.8, GL:P41 | e2e/test_finish.py::Finish.test_stacked_merge_requests | built |
| B228 | When the change reads data of another service, the intent and plan agents search its code first (any code search tool of the host) | S6.2 | plugin/test_pages.py::Agents.test_the_data_of_another_service_is_searched_first | built |
| B229 | The tdd pack: an assertion on each item of a list first checks its size | S11 | plugin/test_pages.py::Agents.test_an_assertion_on_each_item_checks_the_size | built |
| B230 | A change that removes a metric, a log line or an alert: Intent asks what replaces it, and Review makes a finding when nothing does | S6.2, S6.5 | plugin/test_pages.py::Agents.test_a_removed_signal_is_asked_about | built |
| B231 | A criterion whose test proves nothing is a finding on its acceptance test file (when one file holds it), so the question offers Write the test again | S6.5, S6.7 | unit/test_review.py::ScopeAndTitle.test_a_test_that_proves_nothing_is_on_its_acceptance_test | built |
| B232 | An acceptance test may name a removed file in a string or a comment (for example to check that it is gone); only a code use fails | S6.4 | unit/test_acceptance.py::NamesRemoved.test_a_name_in_a_string_or_a_comment_does_not_count | built |
| B233 | The failure text of a step leaves out the help lines of the build tool (Maven, Gradle); a long reason of task stop breaks at words, not cut | S6.4 | unit/test_build.py::FailureText.test_no_help_text_of_the_build_tool | built |
| B234 | Accept the task as done is not offered while a file of the line Removes of the task is still there | S6.4 | e2e/test_build_wrong.py::BuildWrong.test_no_accept_while_a_removed_file_is_there | built |
| B235 | A task whose files had changes before its start and whose test passes at task red gets no repair by rule: build-failed comes at once, with Accept the task as done first | S6.4 | e2e/test_build_wrong.py::BuildWrong.test_a_red_that_passes_on_earlier_work_asks_at_once | built |
| B236 | Finish and push asks for a draft request with git push options (merge_request.create, .draft, .title, and .target for a stacked part after the first); a server that refuses push options gets the same push with none | S6.8, S1 | e2e/test_finish.py::Finish.test_finish_and_push_opens_a_draft | built |
| B237 | After a push that opened a draft, the link is `draft: <link>` and Next says to mark it ready for review; with no draft, Next says to open the request as a draft | S6.8 | unit/test_finish_flow.py::Push.test_the_link_of_a_draft | built |

## Sources that are not lines, and why

The specification decides. These scenarios and problems are not lines, because 0.1.0 does not have the thing
(section 17), or the specification gives a different rule.

- GH:mod-guards, pr-and-pipeline, design, design-on-ask, fresh-review, fresh-not-run, fresh-contest, fresh-ask,
  revise-narrow, three-groups, armed-run, policy-run, stop-keeps-mode, ask-every-stage, budget-stop,
  repair-worse, slow-first-run, slow-at55, broken-first-run, broken-flaky, setup-at-build, coverage-drop
  (as a budget), red-base-after-approval, pyjokes, pyjokes-full, pyjokes-blocked, group-fail,
  group-fail-twice, integrate-fail, failed-checks, blocked-task-amended, blocked-outside-plan (replaced by
  B077 and B078): the mod, the Pipeline stage, the Design stage, the fresh review of the plan, tasks at the
  same time, a budget of repeats, the bench, `check.prove`, a question after each stage.
- GH:context-check, context-fold, flagged-map: the question of the Context Map is not in the specification; the
  optional section "Sources" replaces the map (B138).
- GH:maven (offline, JaCoCo): the specification has no offline mode; the Maven test command is B046.
- GH:upgrade-tidy, upgrade-keep: the specification stops on files of 9.x (B005).
- GH:trivial: the specification has no run with no commit.
- GH:criteria-by-cli, acceptance-wrong-test: the specification has no Check agent and no triage of an acceptance
  test; a changed acceptance test fails Build (B073).
- GH:default-run: its numbers are a floor of 9.8.5; the limits of section 14 replace it.
- GL:P03, P07, P11, P12, P16, P20, P22, P24, P26, P27, P30, P31, P34, P39: rules of the 9.x flow (spec commits,
  chained option commands, worktree setup, interface names, the plan fingerprint, a design check) that
  0.1.0 does not have.
- GL:P08: 0.1.0 builds in the checkout of the person, with no worktree (section 17).
- GL:P14, P17, P18, P35: an environment failure question, a helper agent for the environment and a coverage
  question for one class: not in the specification. A failed step has one repair, then `build-failed`.
- GL:P37: the cost of the main conversation: the specification has no cost row.
- GL:P42: a change in a second repository: 0.1.0 only reads other repositories (B136).
