from eval_extract import run_extract_eval
from eval_update import run_update_eval
from eval_workflow import run_workflow_eval


if __name__ == "__main__":

    print("\n\n========== EXTRACT ==========")
    run_extract_eval()

    print("\n\n========== UPDATE ==========")
    run_update_eval()

    print("\n\n========== WORKFLOW ==========")
    run_workflow_eval()