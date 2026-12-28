"""v69 미리 읽기 일꾼: readstore.py 가 부른다. 인자: 부모 pid, DXF 경로, 열쇠, 보관 폴더, OCS_FIX(0/1)."""
import os
import sys
import threading

os.environ["OPENBLAS_NUM_THREADS"] = "1"      # numpy 가 스레드마다 메모리를 예약한다(행렬 계산은 안 쓴다)

HERE = os.path.dirname(os.path.abspath(__file__))


def _die_with_parent(ppid):
    """본 실행이 끝나거나 죽으면 같이 끝난다."""
    try:
        import ctypes
        k = ctypes.windll.kernel32
        k.OpenProcess.restype = ctypes.c_void_p
        k.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        h = k.OpenProcess(0x00100000, False, ppid)      # SYNCHRONIZE
        if not h:
            os._exit(3)

        def wait():
            k.WaitForSingleObject(h, 0xFFFFFFFF)
            os._exit(3)
        threading.Thread(target=wait, daemon=True).start()
    except Exception:
        os._exit(3)


def main():
    ppid, src, key, directory, ocs = sys.argv[1:6]
    _die_with_parent(int(ppid))
    sys.path[:] = [p for p in sys.path if os.path.normcase(os.path.abspath(p or ".")) != os.path.normcase(HERE)]
    sys.path.insert(0, os.path.dirname(HERE))
    import logging
    logging.getLogger().addHandler(logging.NullHandler())
    logging.getLogger().setLevel(logging.WARNING)
    from takeoff import dxf_source as ds, readstore
    ds.OCS_FIX = bool(int(ocs))
    ds._tolerant_ezdxf()
    readstore.worker(src, key, directory)


if __name__ == "__main__":
    main()
