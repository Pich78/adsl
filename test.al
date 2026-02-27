// Test adsl script
var result_file = "scope/result.json"
on_error: RETRY(max=3)

sub process_item(input: "scope/item.json") -> "scope/processed.json" {
    call agent_x(input: "scope/item.json") -> output: "scope/tmp.json"
    call agent_y(input: "scope/tmp.json") -> output: "scope/processed.json"
}

if call condition_valid(input: "scope/state.json") {
    call process_item(input: "scope/item.json", "scope/helper.txt") -> output: "scope/processed.json"
} else {
    while call should_retry(input: "scope/state.json") {
        call agent_z("scope/retry_config.json") -> output: "scope/retry_state.json"
    }
}
