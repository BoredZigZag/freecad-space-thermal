# SPDX-License-Identifier: MIT OR Apache-2.0
import argparse
import json
from fcst_app import capabilities


def main() -> int:
    parser = argparse.ArgumentParser(description="FCST application and portable project tools")
    parser.add_argument("--capabilities", action="store_true")
    commands = parser.add_subparsers(dest="command")
    from .jobs import parsers as job_parsers
    job_parsers(commands)
    from .exchange import parsers as exchange_parsers
    exchange_parsers(commands)
    from .td import parsers as td_parsers
    td_parsers(commands)
    from .esatan import parsers as esatan_parsers
    esatan_parsers(commands)
    from .discretization import parsers as spatial_parsers
    spatial_parsers(commands)
    from .campaign import parsers as campaign_parsers
    campaign_parsers(commands)
    solve = commands.add_parser("solve-case")
    solve.add_argument("path")
    solve.add_argument("--case", required=True)
    solve.add_argument("--worker", type=str, required=True)
    solve.add_argument("--output", help="Save the solved sparse network to a new portable project")
    edit = commands.add_parser("project-edit")
    edit.add_argument("path")
    edit.add_argument("destination")
    edit.add_argument("field", choices=["power_W", "sink_W_K", "reservoir_K", "conductance_W_K"])
    edit.add_argument("index", type=int)
    edit.add_argument("value", type=float)
    edit.add_argument("--revision", required=True, type=int)
    qualify = commands.add_parser("qualify")
    qualify.add_argument("--gate", choices=["P0"], required=True)
    qualify.add_argument("--reports", required=True)
    qualify.add_argument("--report", required=True)
    inspect = commands.add_parser("project-inspect")
    inspect.add_argument("path")
    inspect.add_argument("--previous", action="store_true")
    page = commands.add_parser("project-page")
    page.add_argument("path")
    page.add_argument("kind", choices=["nodes", "links"])
    page.add_argument("--offset", type=int, default=0)
    page.add_argument("--limit", type=int, default=1024)
    page.add_argument("--sample", type=int, default=0)
    migrate = commands.add_parser("project-migrate")
    migrate.add_argument("source")
    migrate.add_argument("destination")
    recover = commands.add_parser("project-recover")
    recover.add_argument("source")
    recover.add_argument("destination")
    recover.add_argument("--previous", action="store_true")
    args = parser.parse_args()
    if args.capabilities and args.command:
        parser.error("Choose a command or --capabilities")
    if args.capabilities:
        result = capabilities()
    elif args.command:
        from fcst_contracts import ContractError
        from fcst_exchange import ExchangeError
        from pathlib import Path
        from fcst_app.persistence import PersistenceError, recover_package, migrate_project, semantic_hash, save_package
        try:
            if args.command.startswith("campaign-"):
                from .campaign import execute
                result = execute(args)
            elif args.command.startswith(('spatial-', 'subdivision-', 'assembly-')):
                from .discretization import execute
                result=execute(args)
            elif args.command.startswith('esatan-'):
                from .esatan import execute
                result=execute(args)
            elif args.command.startswith(('td-','sinda-')):
                from .td import execute
                result=execute(args)
            elif args.command.startswith("exchange-"):
                from .exchange import execute
                result = execute(args)
            elif args.command.startswith("job-"):
                from .jobs import execute
                result = execute(args)
            elif args.command == "solve-case":
                from .solve import solve_case
                if args.output and Path(args.output).exists():
                    raise PersistenceError("output_exists")
                result = solve_case(recover_package(args.path), args.case, args.worker, output=args.output)
            elif args.command == "project-edit":
                from tempfile import TemporaryDirectory
                from fcst_app import sparse
                from fcst_app.store import ProjectStore
                if Path(args.destination).exists():
                    raise PersistenceError("output_exists")
                with TemporaryDirectory() as folder, ProjectStore.create(Path(folder)/"project.db",
                        package=recover_package(args.path)) as store:
                    result = sparse.apply(store, args.revision, args.field, args.index, args.value)
                    save_package(store.export_package(), args.destination)
            elif args.command == "qualify":
                from fcst_tools.p0 import write_report
                result = write_report(Path(args.reports), Path(args.report))
            elif args.command == "project-page":
                from fcst_app import sparse
                from fcst_app.sparse_review import SparseReview
                package = recover_package(args.path)
                if sparse.mesh(package.model):
                    view = sparse.Network(package.model, package.files.__getitem__).restore(package.files)
                else:
                    view = SparseReview(package)
                result = view.page(args.kind, args.offset, args.limit, args.sample)
            elif args.command == "project-inspect":
                package = recover_package(args.path, previous=args.previous)
                result = {"project_id": package.model["project_id"], "revision": package.model["revision"],
                          "semantic_hash": semantic_hash(package.model), "artifacts": len(package.manifest["artifacts"])}
                from fcst_app import sparse
                if sparse.mesh(package.model):
                    network = sparse.Network(package.model, package.files.__getitem__).restore(package.files)
                    result.update(case_id=network.case_id, nodes=network.nodes, links=network.links,
                                  solved=network.temperatures is not None)
            elif args.command == "project-migrate":
                result = migrate_project(args.source, args.destination)
            else:
                if Path(args.destination).exists() or Path(args.source).resolve() == Path(args.destination).resolve():
                    raise PersistenceError("recovery_requires_new_target")
                result = save_package(recover_package(args.source, previous=args.previous), args.destination)
        except (ContractError, PersistenceError, ExchangeError) as error:
            print(json.dumps({"code": str(error)}))
            return 2
        except OSError:
            print(json.dumps({"code": "storage_unavailable"}))
            return 2
    else:
        parser.error("Choose a command or --capabilities")
    print(json.dumps(result, sort_keys=True))
    if args.command in {"campaign-run", "qualify"} and result["status"] != "passed":
        return 1
    return 1 if args.command and args.command.startswith('spatial-') and result.get('status')=='failed' else 0


if __name__ == "__main__":
    raise SystemExit(main())
