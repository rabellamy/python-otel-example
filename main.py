import logging
from fastapi import FastAPI, Request
from fastapi.responses import PlainTextResponse
import uvicorn

# OpenTelemetry imports
# pyrefly: ignore [missing-import]
from opentelemetry import trace, metrics 
from opentelemetry._logs import set_logger_provider  # type: ignore
from opentelemetry.sdk._logs import LoggerProvider, LoggingHandler  # type: ignore
from opentelemetry.sdk._logs.export import BatchLogRecordProcessor  # type: ignore
from opentelemetry.exporter.otlp.proto.grpc._log_exporter import OTLPLogExporter  # type: ignore

from opentelemetry.sdk.resources import Resource, SERVICE_NAME, SERVICE_VERSION  # type: ignore
from opentelemetry.sdk.trace import TracerProvider  # type: ignore
from opentelemetry.sdk.trace.export import BatchSpanProcessor  # type: ignore
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter  # type: ignore

from opentelemetry.sdk.metrics import MeterProvider  # type: ignore
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader  # type: ignore
from opentelemetry.exporter.otlp.proto.grpc.metric_exporter import OTLPMetricExporter  # type: ignore

from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor  # type: ignore
from opentelemetry.instrumentation.logging import LoggingInstrumentor  # type: ignore

# 1. Setup Resource
resource = Resource.create({
    SERVICE_NAME: "hello-service",
    SERVICE_VERSION: "0.1.0",
})

# 2. Setup Tracing
tracer_provider = TracerProvider(resource=resource)
trace_exporter = OTLPSpanExporter(insecure=True)
tracer_provider.add_span_processor(BatchSpanProcessor(trace_exporter))
trace.set_tracer_provider(tracer_provider)
tracer = trace.get_tracer(__name__)

# 3. Setup Metrics
metric_exporter = OTLPMetricExporter(insecure=True)
metric_reader = PeriodicExportingMetricReader(metric_exporter, export_interval_millis=3000)
meter_provider = MeterProvider(resource=resource, metric_readers=[metric_reader])
metrics.set_meter_provider(meter_provider)
meter = metrics.get_meter(__name__)

# Create the custom metric
hello_counter = meter.create_counter(
    name="hello.requests.count",
    description="Number of hello requests received"
)

# 4. Setup Logging
logger_provider = LoggerProvider(resource=resource)
log_exporter = OTLPLogExporter(insecure=True)
logger_provider.add_log_record_processor(BatchLogRecordProcessor(log_exporter))
set_logger_provider(logger_provider)

# Instrument the standard logging module to include Trace Context and forward to OTel
LoggingInstrumentor().instrument(set_logging_format=True, log_level=logging.INFO)
# Also add the handler so logs go to the OTLP exporter
otel_log_handler = LoggingHandler(level=logging.NOTSET, logger_provider=logger_provider)
logging.getLogger().addHandler(otel_log_handler)
logging.getLogger().setLevel(logging.INFO)

app = FastAPI()

# 5. Instrument FastAPI
FastAPIInstrumentor.instrument_app(app)

logger = logging.getLogger(__name__)

@app.get("/hello", response_class=PlainTextResponse)
async def hello(request: Request):
    # Start a manual span
    with tracer.start_as_current_span("hello-handler") as span:
        # Add a custom attribute to the span
        span.set_attribute("user", "demo")
        
        # Increment metric
        hello_counter.add(1, {"endpoint": "/hello"})
        
        # Structured log that automatically gets TraceID/SpanID injected
        logger.info("Handling hello request", extra={"user": "demo"})
        
        return "Hello, OpenTelemetry World!\n"

if __name__ == "__main__":
    logger.info("Starting server on port 8080")
    uvicorn.run(app, host="0.0.0.0", port=8080)
