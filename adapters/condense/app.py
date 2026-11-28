"""One image, explicit deployment role. Existing deployments default to normalize."""
import os


def main():
    stage = os.environ.get('ROAD_QI_STAGE', 'normalize')
    if stage == 'normalize':
        from adapters.condense.worker import main as run
    elif stage == 'match':
        from adapters.condense.match_worker import main as run
    else:
        raise SystemExit('ROAD_QI_STAGE must be normalize or match')
    run()


if __name__ == '__main__':
    main()
