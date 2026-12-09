"""Si google-cloud-bigquery no está instalado (p. ej. sin internet), se usa un
sustituto mínimo para probar la lógica de carga sin conectarse a la nube."""
import sys
import types

try:
    from google.cloud import bigquery  # noqa: F401
except ImportError:
    class _Obj:
        def __init__(self, *args, **kwargs):
            self.args, self.__dict__["kw"] = args, kwargs
            self.__dict__.update(kwargs)

    class ArrayQueryParameter:
        def __init__(self, name, type_, values):
            self.name, self.type_, self.values = name, type_, values

    bq = types.ModuleType("google.cloud.bigquery")
    bq.SchemaField = _Obj
    bq.LoadJobConfig = _Obj
    bq.QueryJobConfig = _Obj
    bq.ArrayQueryParameter = ArrayQueryParameter
    bq.SourceFormat = types.SimpleNamespace(NEWLINE_DELIMITED_JSON="NEWLINE_DELIMITED_JSON")
    bq.WriteDisposition = types.SimpleNamespace(WRITE_TRUNCATE="WRITE_TRUNCATE")
    bq.Client = object
    google = sys.modules.setdefault("google", types.ModuleType("google"))
    cloud = sys.modules.setdefault("google.cloud", types.ModuleType("google.cloud"))
    google.cloud = cloud
    cloud.bigquery = bq
    sys.modules["google.cloud.bigquery"] = bq
