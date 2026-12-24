from statistics import median
from time import perf_counter
from tests.test_transfer import Transfer, BLOCK, send, receive
from unittest.mock import patch

def main():
    case = Transfer()
    case.setUp()
    try:
        for unique in (4, 16):
            data = b"".join(bytes([i % unique]) * BLOCK for i in range(16))
            case.path.write_bytes(data)
            job = send(case.client, case.path)["id"]
            times = []
            for i in range(6):
                dest = case.path.with_suffix(f".{unique}-{i}")
                with patch.object(case.client, "request", wraps=case.client.request) as calls:
                    start = perf_counter()
                    receive(case.client, job, dest)
                    times.append(round(1000 * (perf_counter() - start), 1))
                assert dest.read_bytes() == data
                gets = sum(c.args[1].startswith("/blocks/") for c in calls.call_args_list)
                print(unique, gets, times[-1], flush=True)
            print("median ms", median(times))
    finally:
        case.doCleanups()


if __name__ == "__main__":
    main()
