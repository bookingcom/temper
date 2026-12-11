# The behaviors of Temper

One line for each behavior. The test is a path below `tests/`, then `::Class.method`. A line with the
status `built` fails `tests/plugin/test_behaviors.py` when its test does not exist. At a release each line
is `built`.

| Id | Behavior | Test | Status |
|---|---|---|---|
| B001 | The CLI stops with one clear line in a folder that is not a git repository | unit/test_repo.py::Stops.test_a_folder_that_is_not_a_git_repository | built |
| B002 | The CLI stops when HEAD is detached | unit/test_repo.py::Stops.test_a_detached_head | built |
| B003 | The CLI stops when `.temper/` is a symlink, and writes nothing through it | unit/test_repo.py::Stops.test_temper_folder_is_a_symlink | built |
| B004 | The CLI stops in the home folder | unit/test_repo.py::Stops.test_the_home_folder | built |
| B005 | The CLI stops when `.temper/` holds files of 9.x, names them and gives the move command | unit/test_repo.py::Stops.test_files_of_temper_9 | built |
| B006 | Temper never reads or changes a file of 9.x | unit/test_repo.py::Stops.test_files_of_temper_9_are_not_changed | built |
| B007 | The CLI stops on a Python older than 3.9 | unit/test_repo.py::Stops.test_python_older_than_3_9 | built |
| B008 | A start while a run is active does not start a second run | unit/test_repo.py::Stops.test_a_run_that_is_active | built |
| B009 | The slug: lower case, the first five words, hyphens, at most 40 characters | unit/test_repo.py::Slug.test_lower_case_first_five_words_with_hyphens | built |
| B010 | A slug that exists gets `-2`, `-3` ... | unit/test_repo.py::Slug.test_a_slug_that_exists_gets_a_number | built |
| B011 | The default branch: the target of origin/HEAD, else `main`, then `master` | unit/test_repo.py::DefaultBranch.test_the_target_of_origin_head | built |
| B012 | `state.json` holds each field of section 7, with a timestamp for each move | unit/test_store.py::State.test_start_writes_each_field_of_the_state | built |
| B013 | A missing or broken `state.json` stops the CLI with one clear line | unit/test_store.py::State.test_a_broken_state_stops_with_one_line | built |
| B014 | A lock with no state stops the CLI with one clear line | unit/test_store.py::State.test_a_lock_with_no_state_stops_with_one_line | built |
| B015 | `.temper/.gitignore` is `*`: git ignores all of `.temper/`, so no file of a run goes into a commit | unit/test_store.py::State.test_gitignore_keeps_the_run_files_out_of_git | built |
| B016 | The ledger has one line for each test run, written only by the CLI that runs the command | unit/test_ledger.py::Ledger.test_a_run_is_recorded_with_its_command_exit_code_and_seconds | built |
| B017 | A project command runs with the environment of the person, with only the variables of check.env added | unit/test_ledger.py::Ledger.test_the_command_runs_in_the_root_with_the_environment_unchanged | built |
| B018 | `gates.json` holds each check row with pass, fail or not measured | unit/test_gates.py::Gates.test_rows_are_recorded_with_pass_fail_or_not_measured | built |
| B019 | Only a fail that the person did not accept blocks; a row that did not run is not a fail | unit/test_gates.py::Gates.test_only_a_fail_that_is_not_accepted_blocks | built |
| B020 | The config has six keys, in the form of section 8, with the defaults of section 8 | unit/test_config.py::Parse.test_each_form_of_the_five_keys | built |
| B021 | An unknown key or a value of the wrong form stops the CLI with one clear line | unit/test_config.py::Parse.test_an_unknown_key | built |
| B022 | `check.commands.test` of the config is the test command of the run | unit/test_config.py::Load.test_start_keeps_the_test_command_of_the_config | built |
| B023 | The CLI finds a word only when it is the first word and nothing follows it | unit/test_words.py::StartOutput.test_a_word_with_text_after_it_is_a_request | built |
| B024 | `status`: the stage, the question that waits (also after Stop), the last summary | unit/test_words.py::StatusAndReport.test_status_at_a_question_shows_its_id_and_the_last_summary | built |
| B025 | `report` during a run: what the report holds so far | unit/test_words.py::StatusAndReport.test_report_so_far_has_the_request_route_stage_answers_and_times | built |
| B026 | `report` with no run: the newest `report.md`, or one line | unit/test_words.py::StartOutput.test_report_with_no_run_prints_the_newest_report | built |
| B027 | `status` and `report` change nothing | unit/test_words.py::StatusAndReport.test_status_and_report_change_nothing | built |
| B028 | `next` gives the same action until its `agent-done` or `answer` arrives | unit/test_cli.py::IntentRun.test_next_gives_the_same_action_until_agent_done | built |
| B029 | `start` prints the first action as `next` does | unit/test_words.py::StartOutput.test_a_request_prints_the_first_action_as_next_does | built |
| B030 | Typed text goes on standard input, never on a command line, and is kept as typed | e2e/test_start_run.py::StartRun.test_more_then_change_with_typed_text | built |
| B031 | "More" makes the second menu with the same id | unit/test_cli.py::IntentRun.test_more_gives_the_second_menu_with_the_same_id | built |
| B032 | Typed text that names an option counts as that option | unit/test_cli.py::IntentRun.test_typed_text_that_names_an_option_counts_as_that_option | built |
| B033 | Other typed text at an approval counts as Change | e2e/test_start_run.py::StartRun.test_typed_text_at_the_approval_counts_as_change | built |
| B034 | Other typed text at a question that is not an approval: the question is asked again | unit/test_cli.py::IntentRun.test_wrong_id_or_number_changes_nothing | built |
| B035 | `agent-done intent` needs `intent.md` with each section | unit/test_cli.py::IntentRun.test_agent_done_refuses_a_missing_section | built |
| B036 | Missing form: one more start with the reason, then the question `agent-failed` | unit/test_cli.py::IntentRun.test_two_missing_documents_ask_agent_failed | built |
| B037 | A document that fails its checks starts its agent one more time, then `agent-failed` | e2e/test_intent_run.py::Intent.test_a_failed_check_of_a_document | built |
| B038 | The person never gets an approval for a document that fails its checks | e2e/test_intent_run.py::Intent.test_no_approval_for_a_failing_document | built |
| B039 | A start line before each agent, with the stage and the model | unit/test_cli.py::IntentRun.test_first_action_is_the_intent_agent_with_its_start_line | built |
| B040 | A summary with five parts after each stage | unit/test_cli.py::IntentRun.test_summary_and_approval_question | built |
| B041 | The summary box has short rule lines that a model copies correctly | e2e/test_start_run.py::StartRun.test_the_summary_box_has_short_rule_lines | built |
| B135 | One pair of quotes around the whole request is removed | unit/test_words.py::StartOutput.test_one_pair_of_quotes_around_the_whole_text_is_removed | built |
| B136 | The agents read other repositories with a code search tool of the host, and only read | e2e/test_intent_run.py::Intent.test_other_repositories_section | built |
| B137 | "Other repositories" with no tool connected says so, and is not a fail | unit/test_intent.py::IntentChecks.test_no_search_tool_is_not_a_fail | built |
| B138 | The lines `missing` of the section "Sources" of `plan.md` are the row "Missing" of the summary of Plan, with no question and no check | e2e/test_plan_run.py::Plan.test_sources_in_the_summary | built |
| B139 | The open questions are asked together, one tab each, at most four; a typed answer in a tab is the answer | e2e/test_intent_run.py::Intent.test_a_typed_answer_in_a_tab_is_the_answer | built |
| B140 | "Share it": the main conversation makes an HTML page outside the project, then asks how to share it | plugin/test_pages.py::CommandPage.test_share_makes_a_page_outside_the_project_then_asks_how | built |
| B141 | The Intent summary shows the words of each criterion and how it is proved, and says what the baseline is | unit/test_cli.py::IntentRun.test_summary_and_approval_question | built |
| B142 | `intent.md` has the sections of 6.2: Problem with an example, Users, Scope, criteria with a source, Decisions | unit/test_intent.py::IntentChecks.test_a_missing_section_fails | built |
| B143 | The CLI moves each answered question, with its answer, from Open questions to Decisions | unit/test_intent.py::OpenQuestions.test_the_cli_moves_the_question_and_its_answer_to_decisions | built |
| B144 | A validation is a test level (unit, integration, end-to-end) or "by hand" with a reason | unit/test_intent.py::IntentChecks.test_by_hand_needs_a_reason | built |
| B145 | After the answers, the intent agent starts again to make each section follow the decisions, with no new question | e2e/test_intent_run.py::Intent.test_the_agent_updates_the_document_after_the_answers | built |
| B146 | "Share it": the CLI gives a copy with no Complexity and the path of the page, and prints the path after it | unit/test_cli.py::IntentRun.test_share_then_the_same_question | built |
| B147 | "Share it" asks the question `share` (Publish it, then typed where / Keep the file); the action carries where | unit/test_cli.py::IntentRun.test_publish_it_takes_where_as_typed_text | built |
| B148 | Typed "Share it <where>" at an approval shares at once; typed text at `share` is where | unit/test_cli.py::IntentRun.test_typed_share_it_at_the_approval_shares_at_once | built |
| B149 | Approval 2 has Share it and More -> Change the plan / Grill me / Teach me / Stop; typed text counts as Change | e2e/test_plan_run.py::Plan.test_change_the_plan | built |
| B150 | The approval of the plan makes the branch, lifts the write hold and installs the commit gate | e2e/test_plan_run.py::Plan.test_no_file_changes_before_the_click | built |
| B151 | A plan that fails its checks starts the plan agent one more time with the failed rows, then `agent-failed` | e2e/test_plan_run.py::Plan.test_a_failing_plan_goes_back_to_its_agent | built |
| B152 | A summary comes alone with the action show, one time; then its question, short, with no summary | unit/test_cli.py::IntentRun.test_summary_and_approval_question | built |
| B153 | The CLI draws the flow of the plan: rows Flow, Proves, Design and After in the summary, and ASCII and Mermaid with the tasks in `plan.md` | e2e/test_plan_run.py::Plan.test_the_overview_in_plan_md | built |
| B154 | The hook denies a question whose words are not those of the CLI, and gives the exact question | unit/test_guard_hold.py::Words.test_a_changed_question_or_label_is_denied_with_the_exact_question | built |
| B155 | A summary after each group of Build; after the last group, the box of the group and then the box of Build, in one `show` | e2e/test_build_run.py::Build.test_summaries | built |
| B156 | A failed group check or a changed acceptance test is a `fail` row of the group in `gates.json` | e2e/test_build_run.py::Build.test_fail_rows_of_a_group | built |
| B042 | The model writes the line `[temper show]`; the hook shows `show` character for character in its place | unit/test_show_text.py::ShowText.test_the_marker_shows_the_text | built |
| B043 | A question has two to four options; the first repairs the cause; an option that cannot work is not offered | unit/test_questions.py::Questions.test_each_question_has_two_to_four_options | built |
| B044 | A question that waits is never replaced by a different question | unit/test_questions.py::Questions.test_a_waiting_question_stays | built |
| B045 | The baseline starts in the background at the start, and the CLI returns at once | unit/test_baseline.py::Baseline.test_starts_in_the_background | built |
| B046 | The test command is found from the root: npm, Maven, Gradle (with or without gradlew), pytest, make | unit/test_baseline.py::FindCommand.test_finds_the_test_command | built |
| B047 | A failing line holds FAIL, ERROR, not ok, ✗ or ✕; at most 200 are kept | unit/test_baseline.py::Output.test_failing_lines | built |
| B048 | A baseline that died is `died`, handled as `none` | unit/test_baseline.py::Baseline.test_died | built |
| B049 | Before the approval that lifts the hold, the CLI waits for a baseline that runs | e2e/test_plan_run.py::Plan.test_waits_for_the_baseline | built |
| B050 | A red or missing baseline asks `baseline`: Go on / Give a command / Stop | e2e/test_plan_run.py::Plan.test_red_baseline_question | built |
| B051 | With no test command and "Go on", each check that needs a test run is not measured | unit/test_check.py::Check.test_no_test_command_is_not_measured | built |
| B052 | A branch from a commit that is not the baseline commit runs the baseline again, with no question | e2e/test_build_run.py::Build.test_baseline_again_on_a_new_base | built |
| B053 | Coverage is the last value with `%`; with none it is not measured | unit/test_baseline.py::Output.test_coverage_number | built |
| B054 | The intent agent reads and does not write; ticket text is data | e2e/test_intent_run.py::Intent.test_the_agent_writes_only_intent_md | built |
| B055 | Intent checks: each section, each criterion with an id and a validation, no open question | unit/test_intent.py::IntentChecks.test_each_row | built |
| B056 | Each open question is asked one at a time; the CLI writes the answer into `intent.md` | e2e/test_intent_run.py::Intent.test_open_questions | built |
| B057 | Approval 1 of the full route; lite only when Complexity is simple | e2e/test_lite_run.py::Lite.test_option_lite_at_approval_1 | built |
| B058 | "Share it" makes a page and the same approval comes again | e2e/test_start_run.py::StartRun.test_share_then_the_same_approval_comes_again | built |
| B059 | Grill me and Teach me change no file, then the same approval comes again | e2e/test_intent_run.py::Intent.test_skills_come_back | built |
| B060 | Before the approval that lifts the hold, no project file, branch or commit changes | e2e/test_start_run.py::StartRun.test_approve_the_intent | built |
| B061 | The plan: groups, tasks with files and a test command, scenarios for each criterion | unit/test_plan.py::PlanChecks.test_each_row | built |
| B062 | A file that a new file must be registered in is in the group that needs it first | e2e/test_plan_run.py::Plan.test_registered_file_in_a_group | built |
| B063 | A plan with a path of park-on-touch: the summary and approval 2 say so | e2e/test_plan_run.py::Plan.test_park_on_touch_named | built |
| B064 | Approval 2: option 1 first on the default branch, option 2 first on each other branch | e2e/test_plan_run.py::Plan.test_branch_options_order | built |
| B065 | Option 1: fetch, then the branch from origin/<default>; the local default branch is not touched | e2e/test_plan_run.py::Plan.test_new_branch_from_origin | built |
| B066 | With no origin or a failed fetch, the branch starts from the local default branch, and the summary says so | e2e/test_plan_run.py::Plan.test_no_origin | built |
| B067 | `feature/<slug>` that exists gives `-2` | e2e/test_plan_run.py::Plan.test_branch_that_exists | built |
| B068 | Option 1 is not offered with uncommitted changes to tracked files, and the question says why | e2e/test_plan_run.py::Plan.test_dirty_tree | built |
| B069 | The plan again after Build started: no branch options; the hold stays off | e2e/test_build_wrong.py::BuildWrong.test_the_plan_again | built |
| B070 | The acceptance agent reads only the intent and makes new files only | e2e/test_build_run.py::Build.test_acceptance_new_files_only | built |
| B071 | `acceptance record`: red is normal; `already true` asks nothing and the summary shows it | e2e/test_build_run.py::Build.test_acceptance_record | built |
| B072 | Acceptance files move into `.temper/acceptance/` and come back when their group starts | e2e/test_build_run.py::Build.test_acceptance_files_move | built |
| B073 | A change to an acceptance test file fails the Build check | unit/test_build.py::BuildChecks.test_acceptance_changed | built |
| B074 | One agent start for each task, with task red then task green in the ledger | e2e/test_build_run.py::Build.test_one_start_for_each_task | built |
| B075 | The end of a group: the group check, the due acceptance tests, then one commit | e2e/test_build_run.py::Build.test_group_commit | built |
| B076 | The CLI's commits run the hooks of the person; a refusal is a failed step with the output | e2e/test_build_wrong.py::BuildWrong.test_hook_refuses | built |
| B077 | A file of a different group: restored, the task runs again, question A only if it fails again | e2e/test_build_wrong.py::BuildWrong.test_file_of_other_group | built |
| B078 | A file in no group: question B with Allow / Remove / Change the plan / Stop | e2e/test_build_wrong.py::BuildWrong.test_file_in_no_group | built |
| B079 | Files that the person changed before a task are not the task's change | e2e/test_build_wrong.py::BuildWrong.test_files_changed_before | built |
| B080 | A path that git ignores is never compared and never committed | e2e/test_build_wrong.py::BuildWrong.test_ignored_path | built |
| B081 | "Allow" holds for the rest of the run; not for an acceptance file or a park-on-touch path | e2e/test_build_wrong.py::BuildWrong.test_allow_holds | built |
| B082 | A failed step gets one repair by rule, then `build-failed` | e2e/test_build_wrong.py::BuildWrong.test_one_repair_then_question | built |
| B083 | On a park-on-touch path there is no repair by rule | e2e/test_build_wrong.py::BuildWrong.test_park_on_touch_no_repair | built |
| B084 | A failure never removes code that is done | e2e/test_build_wrong.py::BuildWrong.test_failure_keeps_code | built |
| B085 | A later start that passes on earlier work makes the task done | e2e/test_build_wrong.py::BuildWrong.test_later_start_passes | built |
| B086 | A first start that passes at task red gets no repair by rule: build-failed comes at once, with "Accept the task as done" first | e2e/test_build_wrong.py::BuildWrong.test_first_start_passes | built |
| B087 | Change the plan after Build: finished groups stay; a same task keeps its red run | e2e/test_build_wrong.py::BuildWrong.test_change_plan_keeps_done | built |
| B088 | The CLI reads the run state from `state.json` only, never from the git log | e2e/test_cases.py::Cases.test_case_2_after_a_loop_back_to_plan | built |
| B089 | Case 1 of section 16: a task that changed a file of a different group goes on; a typed "allow" counts | e2e/test_cases.py::Cases.test_case_1_a_file_of_a_different_task | built |
| B157 | Case 3 of section 16: a task that runs again after its test passed on earlier work is done, with no question | e2e/test_cases.py::Cases.test_case_3_a_task_that_runs_again | built |
| B158 | Case 4 of section 16: rows in two list files of no group: question B names both, and Allow commits them | e2e/test_cases.py::Cases.test_case_4_rows_in_two_list_files | built |
| B159 | The show of an agent is only its start line; boxes and approval lines come before it with the action show | e2e/test_build_run.py::Build.test_the_show_of_an_agent_is_its_start_line | built |
| B090 | Review gets the list of changed files and writes `review.json` | e2e/test_review_run.py::Review.test_review_json | built |
| B091 | Review checks: each changed file read, each criterion has an entry | unit/test_review.py::ReviewChecks.test_each_row | built |
| B092 | A criterion with `false` becomes a finding at the level high | unit/test_review.py::ReviewChecks.test_false_is_high | built |
| B093 | A finding number never changes; a later Review answers each kept finding | unit/test_review.py::ReviewChecks.test_numbers_stay | built |
| B094 | `findings`: the person sees each finding before its repair | e2e/test_review_run.py::Review.test_findings_first | built |
| B095 | Repair: one start with each open finding, then `fix(<slug>): repair <n>`, then the checks again | e2e/test_review_run.py::Review.test_repair | built |
| B096 | Accept a finding: by option or by number, with a typed reason, in the summary and the report | e2e/test_review_run.py::Review.test_accept | built |
| B097 | Findings below the blocking level only: Repair / Go on / Stop; Go on leaves them open, in the summary and the report | e2e/test_review_run.py::Review.test_low_finding | built |
| B098 | Check runs each command that is set; a command that is not set is not measured | unit/test_check.py::Check.test_commands | built |
| B099 | With a red baseline, `test` passes when each failing line was a failing line of the baseline | unit/test_check.py::Check.test_red_baseline_compare | built |
| B100 | Coverage passes when it is not below the baseline | unit/test_check.py::Check.test_coverage | built |
| B160 | A failed command of Check is a finding: the question `findings` asks first, with Repair and Accept | e2e/test_check_run.py::Check.test_failed_command_asks_first | built |
| B161 | After a repair, Review and Check run again; a command that passes now sets its finding to repaired | e2e/test_check_run.py::Check.test_repair_of_a_failed_command | built |
| B101 | `report.md` holds each part of 6.8, with the time worked and the time waited | e2e/test_finish.py::Finish.test_report | built |
| B102 | Finish makes no commit of its own; the documents of the run stay in `.temper/specs/<slug>/`, not committed; the run ends and the lock goes | e2e/test_finish.py::Finish.test_finish | built |
| B103 | Finish and push is not offered with no origin; a failed push asks with the same id | e2e/test_finish.py::Finish.test_push_that_fails | built |
| B104 | Change at approval 3: one more task, `fix(<slug>): change <n>`, the checks again | e2e/test_finish.py::Finish.test_change | built |
| B162 | Approval 3: the question has the path of report.md and the summary of Check; report.md is printed after Finish; More gives Teach me and Stop, and Stop continues at approval 3 | e2e/test_finish.py::Finish.test_teach_me_and_stop | built |
| B163 | Finish and push: `git push -u origin <branch>` with the commits of the run, and no commit of Finish; the summary of Finish shows the output of git | e2e/test_finish.py::Finish.test_finish_and_push | built |
| B164 | At approval 3, typed text that names no option counts as Change | e2e/test_finish.py::Finish.test_typed_text_is_change | built |
| B165 | A change that breaks an acceptance test is a line of the question `findings`, after change <n> | e2e/test_finish.py::Finish.test_change_that_fails_a_build_check | built |
| B166 | The review prompt names the acceptance test files and the rule: an overlap with task tests is no finding, and no finding asks to change them | e2e/test_review_run.py::Review.test_acceptance_files_named_to_review | built |
| B167 | A finding on an acceptance test file gets no Repair; with other findings, Repair takes only those | e2e/test_review_run.py::Review.test_repair_takes_only_the_findings_it_can_change | built |
| B168 | A repair that changes no file: no Review again, the question says so, and Repair is not offered again for those findings | e2e/test_review_run.py::Review.test_a_repair_that_changes_no_file | built |
| B169 | After a repair or a change: the acceptance tests and the test command of the run; a failure gets one more start by rule; Check does not run a green test command again on the same commit | e2e/test_review_run.py::Review.test_tests_after_a_repair | built |
| B170 | The summary of Finish has the rows Flow and Report; the terminal does not print the whole report; the report has the flow, the criteria with no duplicate proof lines, and the commits in order with their titles | e2e/test_finish.py::Finish.test_report | built |
| B172 | `intent.md` has Complexity (`simple` or `not simple`) with a line `Why:`; the check needs both; the summary of Intent shows it and what it means for the run | unit/test_intent.py::IntentChecks.test_complexity_needs_its_word_and_why | built |
| B105 | Stop saves the run; `/temper:temper` with no text continues at the same question | e2e/test_start_run.py::StartRun.test_stop_then_continue_at_the_same_question | built |
| B106 | `abandon` puts back each acceptance file, removes the state and the lock, and nothing else | e2e/test_build_run.py::Build.test_abandon_puts_back_the_acceptance_files | built |
| B107 | A stopped run before the approval keeps the write hold, and the deny names `abandon` | unit/test_guard_hold.py::Hold.test_deny_names_abandon | built |
| B108 | `second-start`: Continue / Abandon it and start the new one / Stop | unit/test_abandon.py::SecondStart.test_second_start | built |
| B109 | The lite route: Intent, approval 1 with branches, acceptance, one task, Review, Check, approval 3 | e2e/test_lite_run.py::Lite.test_lite_run | built |
| B110 | Lite: T1 is the set of acceptance tests; each `already true` means no agent start | e2e/test_lite_run.py::Lite.test_already_true | built |
| B111 | Lite limits: at most 10 non-test files and no park-on-touch path, else `lite-limit` | e2e/test_lite_run.py::Lite.test_lite_limit_then_make_a_plan | built |
| B112 | Make a plan from lite: each changed path in one group; red at task red is "done before the plan" | e2e/test_lite_run.py::Lite.test_lite_limit_then_make_a_plan | built |
| B113 | A summary counts the stages of its route | unit/test_terminal.py::Terminal.test_stage_count | built |
| B114 | The bug run: rca, approval 1 lifts the hold, one test then the fix, one commit on fix/<slug> | e2e/test_fix_run.py::Fix.test_bug_run | built |
| B115 | The bug run does not ask about a red baseline | e2e/test_fix_run.py::Fix.test_red_baseline_recorded | built |
| B116 | The write hold denies a project file write before the approval, and only denies or says nothing | unit/test_guard_hold.py::Hold.test_denies_a_project_file | built |
| B117 | The write hold says nothing with no active run, and fails open on each error | unit/test_guard_hold.py::Hold.test_fails_open_on_a_broken_state | built |
| B118 | The commit gate refuses a commit on the run's branch while a fail is not accepted | unit/test_gate_hook.py::GateHook.test_refuses_on_fail | built |
| B119 | The commit gate lets the CLI's commits through, and does nothing on other branches | unit/test_gate_hook.py::GateHook.test_other_branch | built |
| B120 | The installer works when the repository has hooks of its own, and never writes over one | unit/test_install.py::Install.test_existing_hook | built |
| B121 | `init --remove` takes back exactly what it set | unit/test_install.py::Install.test_remove | built |
| B122 | The CLI makes no network call; fetch and push only after an approval | unit/test_rules_cli.py::Rules.test_no_network | built |
| B123 | The files and the texts of `plugin/` obey the rules of section 13 | plugin/test_rules.py::PluginFiles.test_each_file_has_an_allowed_extension | built |
| B124 | The limits of section 14 hold | plugin/test_limits.py::Limits.test_files_in_plugin | built |
| B125 | No internal word in a file of the repository | plugin/test_rules.py::Texts.test_no_internal_word_in_the_repository | built |
| B126 | The CLI is Python 3.9, standard library only | plugin/test_rules.py::Python.test_no_syntax_newer_than_3_9 | built |
| B127 | The sample project exists in Python, Maven and Gradle, and its tests pass | e2e/test_samples.py::Samples.test_maven | built |
| B128 | Each line of this file with the status built has a test that exists | plugin/test_behaviors.py::Behaviors.test_each_built_line_has_a_test | built |
| B129 | A clean feature run asks exactly the three approvals | e2e/test_finish.py::Finish.test_three_approvals_only | built |
| B130 | A clean bug run asks exactly two approvals | e2e/test_fix_run.py::Fix.test_two_approvals_only | built |
| B131 | A failed check of a group (it runs the tests of the scenarios) names the group, the command and the exit code | e2e/test_build_wrong.py::BuildWrong.test_group_check_fails | built |
| B132 | The summary shows the model that the agent file names | unit/test_cli.py::IntentRun.test_summary_and_approval_question | built |
| B133 | Each repair names the criterion or the finding that it serves | e2e/test_review_run.py::Review.test_repair_names_finding | built |
| B134 | A check command of a group is a part of the plan check, and a failed one is a failed step with one repair | e2e/test_build_wrong.py::BuildWrong.test_group_check_fails | built |
| B173 | An agent names a file of another group with task need: question A comes at once, with its reason | e2e/test_build_smooth.py::BuildSmooth.test_need_asks_question_a_at_once | built |
| B174 | An agent that stops gives its reason with task stop; build-failed shows it; with no changed file there is no repair by rule | e2e/test_build_smooth.py::BuildSmooth.test_stop_with_no_change_asks_at_once | built |
| B175 | A repair that fails with the same reason: the question says so, and the options keep their order | e2e/test_build_smooth.py::BuildSmooth.test_the_same_failure_says_so | built |
| B176 | A guard task of the plan has one task guard run that must pass, and no red run | e2e/test_build_smooth.py::BuildSmooth.test_a_guard_task | built |
| B177 | A red run that fails the same way as a failed baseline is not a red | e2e/test_build_smooth.py::BuildSmooth.test_a_red_that_fails_as_the_baseline | built |
| B178 | The variables of check.env reach each test run of the CLI | e2e/test_build_smooth.py::Env.test_check_env_reaches_the_task_runs | built |
| B179 | The note of a group repair does not go to the first task of the next group | e2e/test_build_smooth.py::BuildSmooth.test_the_note_of_a_group_repair_does_not_go_to_the_next_group | built |
| B180 | The bug run asks the question baseline when no test command is found; a red result after a typed command is not asked | e2e/test_fix_run.py::NoTests.test_the_question_baseline_comes | built |
| B181 | A check of rca.md that fails starts the rca agent one more time with the failed rows | e2e/test_fix_run.py::Fix.test_a_failing_rca_goes_back_to_its_agent | built |
| B182 | The bug run: one repair by rule, then build-failed with Repair again / Stop | e2e/test_fix_run.py::Fix.test_a_repair_by_rule_then_build_failed | built |
| B183 | Review of the bug run judges the fix against rca.md, with no criteria | e2e/test_fix_run.py::Fix.test_review_judges_against_rca | built |
| B184 | /temper:fix is the page of /temper:temper with start --fix; with no text it continues the saved run | plugin/test_pages.py::FixPage.test_the_rest_is_the_page_of_temper | built |
| B185 | The new branch has the first ticket key of the request (ABC-123, or 123 for #123), and the key leaves the slug | e2e/test_plan_run.py::Plan.test_a_ticket_key_names_the_branch | built |
| B186 | `branch: <name>` at the approval that lifts the hold: the name is checked, then the approval comes again with it | e2e/test_plan_run.py::Plan.test_a_typed_branch_name | built |
| B187 | "Write the test again": the acceptance agent writes the acceptance test file again; the CLI commits it as a repair, and Review reads it | e2e/test_review_run.py::Review.test_write_the_test_again | built |
| B188 | "Write the test again" fails when the file did not change, and asks agent-failed after two times | e2e/test_review_run.py::Review.test_write_again_must_change_the_test | built |
| B189 | A failed test that comes from a finding on an acceptance test file gets no Repair, and one Accept of the finding covers it | e2e/test_review_run.py::Review.test_one_accept_covers_the_effects | built |
| B190 | An accept reason that is only the label of an option is refused, and the question waits | e2e/test_review_run.py::Review.test_a_reason_that_names_an_option_is_refused | built |
| B191 | The start by rule after the tests failed says "again: the tests failed after it" | e2e/test_review_run.py::Review.test_tests_after_a_repair | built |
| B192 | An accepted failed test command is named at approval 3 and in the summary of Finish | e2e/test_check_run.py::Check.test_a_red_suite_is_named_at_approval_3 | built |
| B193 | Make a plan from lite ends the time of Build; the plan and the wait of the person are not in it | unit/test_lite.py::Limits.test_make_a_plan_ends_the_time_of_build | built |
| B194 | The row Review of the flow counts only the findings of Review, not those of Check | e2e/test_check_run.py::Check.test_a_red_suite_is_named_at_approval_3 | built |
| B195 | The CLI reads the model of each agent from its agent file; an agent file with no model gives `agent: <name>` with no brackets | unit/test_catalog.py::Catalog.test_no_model_prints_the_name_with_no_brackets | built |
| B196 | The main conversation prints only what Temper gives it; during a run the hook shows its other text in italics with the prefix `Claude:` | unit/test_show_text.py::ShowText.test_other_text_in_a_run_shows_with_the_prefix_claude | built |
| B197 | The intent agent puts a text that the request gives into a criterion as it is (no capital letter or full stop added) | plugin/test_pages.py::Agents.test_the_intent_agent_keeps_the_words_of_the_request | built |
| B198 | A repair changes only what each finding names and keeps the style of the code; a repair of a low finding makes no new finding of the same kind | plugin/test_pages.py::Agents.test_a_repair_keeps_the_style_of_the_code | built |
| B199 | The seven packs are there, each with its stages and the level of a finding for Review | unit/test_packs.py::Packs.test_the_seven_packs_are_there | built |
| B200 | The two READMEs, docs/flow.md, docs/getting-started.md and the page give the same install, each agent with its model, each pack, each question, each word and each config key | plugin/test_docs.py::Docs.test_the_flow_names_each_question_and_each_stage | built |
| B201 | Each agent brief is tuned with the faults of the saved runs: no criterion for a result that is true already, no task test that reads git, no finding on an older line or twice for one criterion, no request to change an acceptance test, a change does only what the person asks | plugin/test_pages.py::Agents.test_the_briefs_are_tuned_with_the_saved_runs | built |
| B202 | The four workflows: quality (one required job that needs the tests on Ubuntu and macOS and on Python 3.9, a secret scan and the check for internal words), release on a tag, release-bump by hand, pages from docs/ | plugin/test_workflows.py::Workflows.test_quality_has_one_required_job_that_needs_the_others | built |
| B203 | The flow of Finish gives each stage the same time as its summary | unit/test_finish_flow.py::Flow.test_a_stage_has_the_time_of_its_summary_not_only_of_its_agents | built |
| B204 | intent.md has a Summary (what, who, why, how, done when), a header that the CLI writes (Created, Author, Ticket, Status accepted at approval 1), blocking and deferred questions (only blocking ones are asked), Business Outcome, Source Traceability, and the checks each criterion has a Why and each user has a chain | unit/test_intent.py::OpenQuestions.test_only_a_blocking_question_is_asked | built |
| B205 | A repair agent that cannot repair calls task stop R<n> with its reason, and the question findings shows it; a proposed criterion is optional (CLI check); the intent header keeps no placeholder date; the lite route keeps the status accepted | e2e/test_review_run.py::Review.test_a_repair_agent_that_stops_gives_its_reason | built |
| B206 | The slug has no ticket key and no word of a URL; a request that is only a URL takes its slug from the title of intent.md after approval 1; the scope of each commit is the ticket key, else the slug | e2e/test_lite_run.py::Lite.test_a_ticket_key_is_the_scope_of_each_commit | built |
| B208 | A [by hand] criterion with test_proves_it false is not a finding; the summary of Review and approval 3 list it as a check for the person | unit/test_review.py::ReviewChecks.test_by_hand_is_not_a_finding | built |
| B209 | When the example of the intent has an end result, one criterion states it, and its acceptance test and its scenario go through the code path that gives it | plugin/test_pages.py::Agents.test_the_end_result_goes_through_the_real_code_path | built |
| B210 | For pom.xml the test command is mvn -q verify with the failsafe plugin, else mvn -q test; the summary of Check names the integration tests that mvn -q test does not run | unit/test_baseline.py::FindCommand.test_maven_with_failsafe_runs_verify | built |
| B211 | A red run that passed before a red run that failed is named red passed first, then failed in the summary of Build and in the report | e2e/test_build_run.py::Build.test_a_red_that_passed_first_is_named | built |
| B212 | The title of a repair is the claim of the first finding with a file, at the highest level, else repair <n>: <count> findings; a finding whose part of the intent is out of scope stays open and only Accept closes it | unit/test_review.py::ReviewChecks.test_the_title_of_a_repair | built |
| B213 | A build agent changes a file that is in no group when its work needs it, and question B comes after it; task need for such a file says so | e2e/test_build_smooth.py::BuildSmooth.test_need_for_a_file_in_no_group_says_change_it_now | built |
| B214 | intent.md names its entry points (name, file, new or existing); the plan uses them (a new one is in a group), and the acceptance tests call only them | unit/test_intent.py::OpenQuestions.test_the_entry_points | built |
| B215 | A kept finding that is still open after a repair has the reason of Review; the next repair and the question show it; after 2 repairs that left a finding open, Repair is not offered for it | e2e/test_review_run.py::Review.test_two_repairs_that_leave_a_finding_open | built |
| B216 | The time of a stage leaves out each wait for an answer (a Stop does not end the wait); the Flow of Finish ends with a line Total | unit/test_finish_flow.py::Flow.test_a_stage_leaves_out_the_waits_for_an_answer | built |
| B217 | A task that deletes files has a line Removes: each such file is a file of the task, and a guard task has none | unit/test_plan.py::Removes.test_a_guard_task_removes_nothing | built |
| B218 | An acceptance test that names a file that the plan removes fails the form check of agent-done acceptance | unit/test_acceptance.py::NamesRemoved.test_a_name_as_a_whole_word | built |
| B219 | The first Review has a list scope, one entry for each part of In scope; a part that is not done is a finding at the level high | unit/test_review.py::ScopeAndTitle.test_an_item_that_is_not_done_is_a_high_finding | built |
| B220 | A finding has a title of at most 50 characters; the repair commit uses it, with (+ k more) when it fits in 72 characters | unit/test_review.py::ScopeAndTitle.test_the_repair_title_uses_the_title | built |
| B221 | A finding on an acceptance test file is never out of scope: the question offers Write the test again | unit/test_review.py::ScopeAndTitle.test_a_finding_on_an_acceptance_test_is_not_out_of_scope | built |
| B222 | Each blocking intent question has the option Not known yet: the run takes the first answer, and Finish lists it to confirm before the merge | e2e/test_intent_run.py::Intent.test_not_known_yet | built |
| B223 | After a run that ends with Finish, no file of `.temper/` is in git, git log has no `docs(` commit, and `git status` shows nothing of `.temper/` | e2e/test_finish.py::Finish.test_no_file_of_temper_is_in_git | built |
| B224 | After a push, the row Push has only where it went and the links of the remote; Next gives the merge request link | unit/test_finish_flow.py::Push.test_the_lines_of_a_push | built |
| B225 | Only a failed check row can be accepted | unit/test_gates.py::AcceptOnlyAFail.test_a_pass_stays_not_accepted | built |
| B226 | Finish writes merge-request.md (not committed) from the documents of the run; report.md and the row Next name it | e2e/test_finish.py::Finish.test_the_text_of_the_merge_request | built |
| B227 | Stacked merge requests: after Finish and push, a run with two or more groups can push one branch for each group, each part on top of the one before; the person opens each request | e2e/test_finish.py::Finish.test_stacked_merge_requests | built |
| B228 | When the change reads data of another service, the intent and plan agents search its code first (any code search tool of the host) | plugin/test_pages.py::Agents.test_the_data_of_another_service_is_searched_first | built |
| B229 | The tdd pack: an assertion on each item of a list first checks its size | plugin/test_pages.py::Agents.test_an_assertion_on_each_item_checks_the_size | built |
| B230 | A change that removes a metric, a log line or an alert: Intent asks what replaces it, and Review makes a finding when nothing does | plugin/test_pages.py::Agents.test_a_removed_signal_is_asked_about | built |
| B231 | A criterion whose test proves nothing is a finding on its acceptance test file (when one file holds it), so the question offers Write the test again | unit/test_review.py::ScopeAndTitle.test_a_test_that_proves_nothing_is_on_its_acceptance_test | built |
| B232 | An acceptance test may name a removed file in a string or a comment (for example to check that it is gone); only a code use fails | unit/test_acceptance.py::NamesRemoved.test_a_name_in_a_string_or_a_comment_does_not_count | built |
| B233 | The failure text of a step leaves out the help lines of the build tool (Maven, Gradle); a long reason of task stop breaks at words, not cut | unit/test_build.py::FailureText.test_no_help_text_of_the_build_tool | built |
| B234 | Accept the task as done is not offered while a file of the line Removes of the task is still there | e2e/test_build_wrong.py::BuildWrong.test_no_accept_while_a_removed_file_is_there | built |
| B235 | A task whose files had changes before its start and whose test passes at task red gets no repair by rule: build-failed comes at once, with Accept the task as done first | e2e/test_build_wrong.py::BuildWrong.test_a_red_that_passes_on_earlier_work_asks_at_once | built |
| B236 | Finish and push asks for a draft request with git push options (merge_request.create, .draft, .title, and .target for a stacked part after the first); a server that refuses push options gets the same push with none | e2e/test_finish.py::Finish.test_finish_and_push_opens_a_draft | built |
| B237 | After a push that opened a draft, the link is `draft: <link>` and Next says to mark it ready for review; with no draft, Next says to open the request as a draft | unit/test_finish_flow.py::Push.test_the_link_of_a_draft | built |
| B238 | A new file of the acceptance agent that is in no test entry and no list `support` of the manifest is refused; a support file moves and commits with its test | unit/test_acceptance.py::Form.test_a_new_file_that_no_test_names_is_refused | built |
| B239 | At the end of a group, a file that the run made and that no group and no acceptance test will commit asks the question file-no-group; build output folders do not count | unit/test_build.py::Stray.test_a_file_of_the_run_that_no_group_will_commit | built |
| B240 | Check fails the row "each file that the run changed is in a commit", and does not reuse an earlier test run, when a file of the run is in no commit | unit/test_check.py::Guards.test_a_file_of_the_run_that_no_commit_holds_fails | built |
| B241 | Check fails the row "no test of the project was deleted or lost a test" when the run deleted a test file or a test file has fewer tests, unless a task of the plan removes it | unit/test_testguard.py::Guard.test_a_deleted_test_that_pinned_a_decision | built |
| B242 | Stacked parts: a commit that changes a file of an earlier group makes the parts again, so each repair goes into the part of its group; the last part has the tree of the branch | unit/test_stack.py::Stack.test_a_repair_of_an_earlier_group_goes_into_its_part | built |
| B243 | Before the push, each part except the last is built alone in a clean worktree, one part at each step; a part that does not build stops the push | unit/test_stack.py::Stack.test_a_part_that_needs_a_file_that_no_commit_holds_does_not_build | built |
| B244 | The draft request gets the text of the run as its description: gh for a GitHub origin, glab for another host, nothing for an origin on this computer | unit/test_host.py::Describe.test_github_opens_the_draft_with_its_body | built |
| B245 | When the project has decision records, intent.md needs the section Decision records, and each path that it names is a record of the project | unit/test_intent.py::DecisionRecords.test_the_section_is_needed_when_the_project_has_records | built |
| B246 | The first review writes one entry in decisions for each record of the intent; a record that is not obeyed needs a high or critical finding that names it | unit/test_review.py::Decisions.test_a_record_that_is_not_obeyed_needs_a_high_finding | built |
| B247 | A new decision record of the intent needs a file in a decision folder in the plan; a plan source that is missing or unconfirmed goes back to the plan agent | e2e/test_plan_run.py::Plan.test_a_source_that_is_not_confirmed_goes_back_to_the_plan_agent | built |
| B248 | A blocking question with the answer Not known yet records the row "no blocking question is left" as a fail that the person accepted | e2e/test_intent_run.py::Intent.test_not_known_yet | built |
| B249 | init writes the check commands that the build files of the project show (Maven, Gradle, npm, Python, Go, Makefile), and the config reads them | unit/test_detect.py::Suggest.test_init_writes_the_commands_that_it_finds_and_the_config_reads_them | built |
| B250 | A command that is not set is not measured; the summaries of Check and Finish and report.md say why and give the lines to add to the config | unit/test_check.py::Guards.test_a_command_that_is_not_set_says_why_and_how | built |
| B251 | Coverage comes from the last percent of the output, else from a JaCoCo, Cobertura, lcov or Istanbul report written by the command | unit/test_detect.py::Coverage.test_a_jacoco_report_written_after_the_command_started | built |
| B252 | A repair whose second attempt puts a file back as it was before the repair stops: the question says so, and Repair is not offered for its findings | e2e/test_review_run.py::Review.test_a_repair_that_goes_back_and_forth_stops | built |
| B253 | The second attempt of a repair amends its commit; the subject of a repair commit says what it fixed, with no words of Temper | unit/test_review.py::RepairMessage.test_no_word_of_temper_in_the_history | built |
| B254 | Each row of the ledger names its run; a baseline that passed keeps no failing lines | unit/test_ledger.py::Ledger.test_a_run_names_its_run | built |
| B255 | After gh or glab sets the description, Temper reads it back and compares it with the file; only an equal text is "description verified" | unit/test_host.py::Describe.test_a_description_that_the_host_changed_is_not_verified | built |
| B256 | End to end: with a GitHub origin and gh, the body of the draft is the text of merge-request.md, byte for byte | e2e/test_finish.py::Finish.test_the_draft_gets_the_text_of_the_run_and_temper_reads_it_back | built |
| B257 | The test guard also fails when the run makes a test skip, or a test file has fewer assertions | unit/test_testguard.py::Guard.test_a_skipped_test_and_a_lost_assertion | built |
| B258 | Each loop has a limit: two starts of an agent, then agent-failed; two repairs of a finding; a move back to an earlier stage only from an answer | unit/test_loops.py::Limits.test_only_an_answer_moves_a_run_back_to_an_earlier_stage | built |
| B259 | A new check that keeps failing (Decision records, an unconfirmed source) asks the person after two starts of the agent | e2e/test_intent_run.py::Intent.test_a_missing_section_decision_records_asks_after_two_starts | built |
| B260 | report.md has a section Loops: each start again after a failed check, each repair, and each move back, counted from the state | unit/test_finish_flow.py::Push.test_the_loops_of_a_run | built |
| B261 | A code name in backticks in the section "Decision records" of `intent.md` is not a record path; only a `.md` path is | unit/test_intent.py::DecisionRecords.test_a_code_name_in_backticks_is_not_a_record | built |
| B262 | The commits of a run leave out each file that was dirty before the run and did not change | unit/test_repo.py::Commits.test_the_changes_of_the_run_leave_out_the_files_from_before_it | built |
| B263 | A commit succeeds after the agent staged a delete with git rm | unit/test_repo.py::Commits.test_a_delete_that_git_rm_staged | built |
| B264 | The commit title of a lite run is the title of the intent when the request is only a URL | unit/test_lite.py::CommitTitle.test_a_request_that_is_only_a_url | built |
| B265 | Each commit of a run has the trailers Made-with and Temper-Run, and the request text ends with the attribution and one facts line | e2e/test_finish.py::Finish.test_the_marks_of_temper | built |
| B266 | A run that ends with no Finish adds one line to `.temper/runs.jsonl`; the next Finish counts each such run one time | unit/test_store.py::StoppedRuns.test_each_stopped_run_counts_one_time | built |
| B267 | A fresh review agent reads the plan after the plan checks pass; a blocking finding starts the plan agent again, at most one time | e2e/test_plan_run.py::Plan.test_the_review_of_the_plan | built |
| B268 | The review of the plan starts the plan agent again at most one time, then the plan goes to the person with the findings | unit/test_loops.py::Limits.test_the_review_of_the_plan_starts_the_plan_agent_at_most_one_time | built |
| B269 | A new run starts with no check row and no acceptance test of the last run | unit/test_store.py::NewRun.test_a_new_run_has_no_check_of_the_last_run | built |
| B270 | A repaired finding of a criterion is its newer verdict in report.md and merge-request.md | unit/test_review.py::ReviewChecks.test_a_repaired_criterion_has_the_newer_verdict | built |
| B271 | A test command that exits 0 with each test skipped is never a pass | unit/test_ledger.py::NoTest.test_each_test_skipped_is_not_a_pass | built |
| B272 | An acceptance test that skips each case is not a red, and agent-done acceptance refuses it | unit/test_acceptance.py::Form.test_a_test_that_skips_each_case_is_not_a_red | built |
| B273 | Temper does not offer lite when the intent adds a decision record or has more than 8 criteria | unit/test_intent.py::IntentChecks.test_lite_is_not_offered_for_a_new_record_or_many_criteria | built |
| B274 | The intent agent runs check intent before it ends: the checks of agent-done intent, with no write and no change of step | unit/test_cli.py::IntentSelfCheck.test_the_intent_agent_checks_its_file | built |
| B275 | acceptance record prints the checks of agent-done acceptance, so the agent repairs them before it ends | e2e/test_build_run.py::Build.test_acceptance_that_fails_two_times_asks_agent_failed | built |
| B276 | An abandon at agent-failed records the end agent-failure in runs.jsonl: the step before abandon decides | unit/test_abandon.py::HowItEnded.test_an_abandon_at_agent_failed_is_an_agent_failure | built |
| B277 | A review of the plan of the wrong form two times offers Go on with no review: the review only advises | e2e/test_plan_run.py::Plan.test_a_review_of_the_plan_that_fails_two_times_can_go_on | built |
| B278 | plan.review is one word of auto, always, never (default auto); another value stops Temper with one line | unit/test_config.py::Parse.test_plan_review_is_one_word_of_three | built |
| B279 | plan.review auto: a small plan goes to approval 2 with no review, and the Review row says why | e2e/test_plan_run.py::Plan.test_a_small_plan_has_no_review_by_itself | built |
| B280 | plan.review auto: a plan with a path of autonomy.park-on-touch (or 3 tasks, or 2 groups) has a review by itself | e2e/test_plan_run.py::Plan.test_a_plan_with_a_protected_path_has_a_review_by_itself | built |
| B281 | plan.review never: no review by itself, and the Review row says so | e2e/test_plan_run.py::Plan.test_plan_review_never | built |
| B282 | When no review ran, More > Review the plan starts the review agent, then approval 2 comes again with its findings | e2e/test_plan_run.py::Plan.test_review_the_plan_from_more | built |
| B283 | In the More menu with Review the plan, Grill me or Teach me opens Grill me / Teach me | e2e/test_plan_run.py::Plan.test_grill_me_or_teach_me | built |
| B284 | A changed plan is not reviewed again by itself, also with plan.review always | e2e/test_plan_run.py::Plan.test_a_changed_plan_is_not_reviewed_again | built |
| B285 | When the coverage command is the test command, Check runs it one time and reads the coverage from that run | unit/test_check.py::Rows.test_a_coverage_command_that_is_the_test_command_runs_one_time | built |
| B286 | When the coverage command is the test command, the baseline runs it one time and reads the coverage from that run | unit/test_baseline.py::Baseline.test_a_coverage_command_that_is_the_test_command_runs_one_time | built |
| B287 | The Plan summary marks a task of more than 12 files as large, and shows it also after the first four tasks of its group | unit/test_plan.py::Flow.test_a_large_task_shows_also_after_the_first_four | built |
| B288 | plan.review auto runs the review for a plan of one task with more than 12 files | unit/test_loops.py::Limits.test_plan_review_auto_runs_for_one_large_task | built |
| B289 | report.md says why the review of the plan did not run and marks a review that the person started; the facts tell how it started, its findings by level and the large tasks | unit/test_loops.py::Limits.test_the_report_and_the_facts_tell_how_the_review_of_the_plan_ran | built |
| B290 | A task with no task red run gets a note that asks for the red run, not a repair of the code | unit/test_build.py::RepairNote.test_no_red_run_asks_for_a_red_run_not_a_repair_of_the_code | built |
| B291 | The output in a repair note has no banner of a code generator and no JVM warning about its internals | unit/test_build.py::RepairNote.test_the_tail_has_no_banner_and_no_warning_of_the_jvm | built |
| B292 | The repair note of an agent that stopped gives its reason first and says to stop again when it is still true, not the note for a missing red run | unit/test_build.py::RepairNote.test_an_agent_that_stopped_gets_its_reason_not_the_note_for_no_red_run | built |
| B293 | A test run that stops on a compile or import error is marked as a run that did not build | unit/test_ledger.py::NoBuild.test_the_record_of_a_failed_run_that_did_not_build_says_so | built |
| B294 | The outputs of Maven, Gradle, Kotlin, TypeScript, Python and Go that stop before a test runs did not build; an assertion failure built | unit/test_ledger.py::NoBuild.test_a_compile_or_import_error_is_a_run_that_did_not_build | built |
| B295 | A task red that did not build is not a red | unit/test_build.py::BuildChecks.test_a_red_run_that_did_not_build_is_not_a_red | built |
| B296 | At the end of a group, a hidden acceptance test of a later group that built at its red run and no longer builds fails the group, and it is hidden again | unit/test_build.py::StillBuild.test_a_test_that_does_not_build_after_the_group_fails_the_group | built |
| B297 | A hidden acceptance test that is red on its assertion at the end of an earlier group is right | unit/test_build.py::StillBuild.test_a_test_that_is_red_on_its_assertion_is_right | built |
| B298 | No build check for an acceptance test that did not build at its red run, or that is due in this group | unit/test_build.py::StillBuild.test_no_check_for_a_test_that_did_not_build_at_its_red_run_or_that_is_due_now | built |
| B299 | The Design row joins nested items that end with a period with no semicolon | unit/test_plan.py::Flow.test_nested_design_items_that_end_with_a_period_get_no_semicolon | built |
| B300 | An acceptance test that no task of the group names in its Files may not change | unit/test_build.py::ApprovedChanges.test_a_test_that_no_task_names_may_not_change | built |
| B301 | An acceptance test that a task of the group names in its Files may change, and the group end records its new digest | unit/test_build.py::ApprovedChanges.test_a_test_that_a_task_names_may_change_and_its_new_digest_is_recorded | built |
| B302 | A changed helper file of an acceptance test that no task names keeps the test from a change | unit/test_build.py::ApprovedChanges.test_a_changed_helper_that_no_task_names_keeps_the_test_closed | built |
| B303 | The report and the text of the merge request list each acceptance test that changed | unit/test_build.py::ApprovedChanges.test_the_report_and_the_text_of_the_merge_request_list_each_changed_test | built |
| B304 | A changed acceptance test gets a repair note to undo the change, and the build-failed question names Change the plan as the exit | unit/test_build.py::RepairNote.test_a_changed_acceptance_test_gets_a_note_to_undo_it_and_the_question_names_the_exit | built |
| B305 | One rule says what a red run is: a failure that built, ran a test and differs from the baseline | unit/test_ledger.py::NotRed.test_only_a_failure_that_built_ran_a_test_and_differs_from_the_baseline_is_a_red | built |
| B306 | A compile error is a red only for an acceptance test, which is written before the code | unit/test_ledger.py::NotRed.test_a_compile_error_is_a_red_only_for_an_acceptance_test | built |
| B307 | The facts count each option that the person chose, by question, with no typed text, path or text of a finding | unit/test_build.py::Choices.test_the_facts_count_each_option_that_the_person_chose_with_no_typed_text_or_path | built |
| B308 | task green refuses a task with no red run at once, with the steps to make the red run, so no repair round is lost | e2e/test_build_smooth.py::BuildSmooth.test_task_green_with_no_red_run_refuses_at_once | built |
