"""One image, explicit deployment role. Existing deployments default to normalize."""
import os


def main():
    stage = os.environ.get('ROAD_QI_STAGE', 'normalize')
    if stage == 'normalize':
        from adapters.condense.worker import main as run
    elif stage == 'match':
        from adapters.condense.match_worker import main as run
    elif stage in ('passes', 'rqi'):
        from adapters.condense.score_worker import main as run
    elif stage == 'simulate':
        from sim.publish import main as run
    elif stage == 'decide':
        from adapters.condense.decision_worker import main as run
    else:
        raise SystemExit('ROAD_QI_STAGE must be normalize, match, passes, rqi, decide or simulate')
    run()


if __name__ == '__main__':
    main()
