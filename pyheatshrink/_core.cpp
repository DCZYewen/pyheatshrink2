/* pybind11 bindings for heatshrink encoder/decoder.
 *
 * Exposes stateful Encoder/Decoder classes with a push/pull streaming
 * model mirroring the C sink/poll/finish API. Generator helpers live
 * in the Python layer (pyheatshrink/__init__.py).
 */
#include <pybind11/pybind11.h>
#include <pybind11/pytypes.h>

#include <cstdint>
#include <memory>
#include <stdexcept>
#include <string>

extern "C" {
#include "heatshrink_decoder.h"
#include "heatshrink_encoder.h"
}

namespace py = pybind11;

namespace {

constexpr size_t kPollBufferSize = 2048;

[[noreturn]] void raise_error(const char *api, int code) {
    throw std::runtime_error(std::string("heatshrink ") + api +
                             " failed with code " + std::to_string(code));
}

void validate_params(int window_sz2, int lookahead_sz2) {
    if (window_sz2 < HEATSHRINK_MIN_WINDOW_BITS ||
        window_sz2 > HEATSHRINK_MAX_WINDOW_BITS) {
        throw std::invalid_argument(
            "window_sz2 must be between " +
            std::to_string(HEATSHRINK_MIN_WINDOW_BITS) + " and " +
            std::to_string(HEATSHRINK_MAX_WINDOW_BITS));
    }
    if (lookahead_sz2 < HEATSHRINK_MIN_LOOKAHEAD_BITS ||
        lookahead_sz2 >= window_sz2) {
        throw std::invalid_argument(
            "lookahead_sz2 must be >= " +
            std::to_string(HEATSHRINK_MIN_LOOKAHEAD_BITS) +
            " and < window_sz2");
    }
}

std::string poll_encoder_all(heatshrink_encoder *hse) {
    std::string out;
    uint8_t buf[kPollBufferSize];
    for (;;) {
        size_t produced = 0;
        auto res = heatshrink_encoder_poll(hse, buf, sizeof buf, &produced);
        if (res < 0) raise_error("encoder poll", static_cast<int>(res));
        out.append(reinterpret_cast<const char *>(buf), produced);
        if (res != HSER_POLL_MORE) break;
    }
    return out;
}

std::string poll_decoder_all(heatshrink_decoder *hsd) {
    std::string out;
    uint8_t buf[kPollBufferSize];
    for (;;) {
        size_t produced = 0;
        auto res = heatshrink_decoder_poll(hsd, buf, sizeof buf, &produced);
        if (res < 0) raise_error("decoder poll", static_cast<int>(res));
        out.append(reinterpret_cast<const char *>(buf), produced);
        if (res != HSDR_POLL_MORE) break;
    }
    return out;
}

class PyEncoder {
  public:
    PyEncoder(int window_sz2, int lookahead_sz2)
        : window_sz2_(window_sz2), lookahead_sz2_(lookahead_sz2) {
        validate_params(window_sz2, lookahead_sz2);
        hse_.reset(heatshrink_encoder_alloc(
            static_cast<uint8_t>(window_sz2),
            static_cast<uint8_t>(lookahead_sz2)));
        if (!hse_) throw std::runtime_error("heatshrink_encoder_alloc failed");
    }

    /* Sink data, returning all output that becomes available. */
    py::bytes push(py::bytes data) {
        std::string in(data);
        std::string out;
        {
            py::gil_scoped_release release;
            size_t offset = 0;
            while (offset < in.size()) {
                size_t consumed = 0;
                auto res = heatshrink_encoder_sink(
                    hse_.get(),
                    reinterpret_cast<uint8_t *>(&in[offset]),
                    in.size() - offset, &consumed);
                if (res < 0) raise_error("encoder sink", static_cast<int>(res));
                offset += consumed;
                out += poll_encoder_all(hse_.get());
            }
        }
        return py::bytes(out);
    }

    /* Signal end of input and drain remaining output. */
    py::bytes finish() {
        std::string out;
        {
            py::gil_scoped_release release;
            for (;;) {
                out += poll_encoder_all(hse_.get());
                auto res = heatshrink_encoder_finish(hse_.get());
                if (res < 0) {
                    raise_error("encoder finish", static_cast<int>(res));
                }
                if (res == HSER_FINISH_DONE) break;
            }
        }
        return py::bytes(out);
    }

    void reset() { heatshrink_encoder_reset(hse_.get()); }

    int window_sz2() const { return window_sz2_; }
    int lookahead_sz2() const { return lookahead_sz2_; }

  private:
    struct Deleter {
        void operator()(heatshrink_encoder *p) const {
            heatshrink_encoder_free(p);
        }
    };
    std::unique_ptr<heatshrink_encoder, Deleter> hse_;
    int window_sz2_;
    int lookahead_sz2_;
};

class PyDecoder {
  public:
    PyDecoder(int window_sz2, int lookahead_sz2, int input_buffer_size)
        : window_sz2_(window_sz2), lookahead_sz2_(lookahead_sz2) {
        validate_params(window_sz2, lookahead_sz2);
        if (input_buffer_size < 1 || input_buffer_size > 0xFFFF) {
            throw std::invalid_argument(
                "input_buffer_size must be between 1 and 65535");
        }
        hsd_.reset(heatshrink_decoder_alloc(
            static_cast<uint16_t>(input_buffer_size),
            static_cast<uint8_t>(window_sz2),
            static_cast<uint8_t>(lookahead_sz2)));
        if (!hsd_) throw std::runtime_error("heatshrink_decoder_alloc failed");
    }

    py::bytes push(py::bytes data) {
        std::string in(data);
        std::string out;
        {
            py::gil_scoped_release release;
            size_t offset = 0;
            while (offset < in.size()) {
                size_t consumed = 0;
                auto res = heatshrink_decoder_sink(
                    hsd_.get(),
                    reinterpret_cast<uint8_t *>(&in[offset]),
                    in.size() - offset, &consumed);
                if (res < 0) raise_error("decoder sink", static_cast<int>(res));
                offset += consumed;
                out += poll_decoder_all(hsd_.get());
            }
        }
        return py::bytes(out);
    }

    py::bytes finish() {
        std::string out;
        {
            py::gil_scoped_release release;
            for (;;) {
                out += poll_decoder_all(hsd_.get());
                auto res = heatshrink_decoder_finish(hsd_.get());
                if (res < 0) {
                    raise_error("decoder finish", static_cast<int>(res));
                }
                if (res == HSDR_FINISH_DONE) break;
            }
        }
        return py::bytes(out);
    }

    void reset() { heatshrink_decoder_reset(hsd_.get()); }

    int window_sz2() const { return window_sz2_; }
    int lookahead_sz2() const { return lookahead_sz2_; }

  private:
    struct Deleter {
        void operator()(heatshrink_decoder *p) const {
            heatshrink_decoder_free(p);
        }
    };
    std::unique_ptr<heatshrink_decoder, Deleter> hsd_;
    int window_sz2_;
    int lookahead_sz2_;
};

}  // namespace

PYBIND11_MODULE(_core, m) {
    m.doc() = "pybind11 bindings for the heatshrink data compression library";

    py::class_<PyEncoder>(m, "Encoder", py::dynamic_attr(),
                          "Streaming heatshrink encoder.")
        .def(py::init<int, int>(), py::arg("window_sz2") = 8,
             py::arg("lookahead_sz2") = 4,
             "Create an encoder with a 2^window_sz2 byte window and "
             "2^lookahead_sz2 byte lookahead.")
        .def("_push", &PyEncoder::push, py::arg("data"),
             "Sink bytes and return whatever output becomes available.")
        .def("_finish", &PyEncoder::finish,
             "Signal end of input and return the remaining output.")
        .def("reset", &PyEncoder::reset,
             "Reset the encoder to its initial state for reuse.")
        .def_property_readonly("window_sz2", &PyEncoder::window_sz2)
        .def_property_readonly("lookahead_sz2", &PyEncoder::lookahead_sz2);

    py::class_<PyDecoder>(m, "Decoder", py::dynamic_attr(),
                          "Streaming heatshrink decoder.")
        .def(py::init<int, int, int>(), py::arg("window_sz2") = 8,
             py::arg("lookahead_sz2") = 4, py::arg("input_buffer_size") = 256,
             "Create a decoder; parameters must match those used to encode.")
        .def("_push", &PyDecoder::push, py::arg("data"),
             "Sink bytes and return whatever output becomes available.")
        .def("_finish", &PyDecoder::finish,
             "Signal end of input and return the remaining output.")
        .def("reset", &PyDecoder::reset,
             "Reset the decoder to its initial state for reuse.")
        .def_property_readonly("window_sz2", &PyDecoder::window_sz2)
        .def_property_readonly("lookahead_sz2", &PyDecoder::lookahead_sz2);
}
